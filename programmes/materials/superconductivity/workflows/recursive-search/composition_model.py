# SPDX-License-Identifier: MPL-2.0
"""Small RooSt-style stoichiometry-weighted message-passing ensemble for the field pilot."""

from collections import Counter
import hashlib
import sys

import numpy as np

from sources import RUN


def fit_predictions(rows, training):
    sys.path.insert(0, str(RUN / "runtime/bo-site"))
    import torch
    from torch import nn
    from features import features

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    width = 24

    class Network(nn.Module):
        def __init__(self):
            super().__init__()
            self.embed = nn.Embedding(119, width, padding_idx=0)
            self.messages = nn.ModuleList(
                nn.Sequential(
                    nn.Linear(2 * width, width), nn.SiLU(), nn.Linear(width, width + 1)
                )
                for _ in range(2)
            )
            self.pool = nn.Linear(width, 1)
            self.readout = nn.Sequential(
                nn.Linear(width, width), nn.SiLU(), nn.Linear(width, 4)
            )

        def forward(self, z, w):
            v = self.embed(z)
            logw = w.clamp_min(1e-20).log().masked_fill(w == 0, -1e9)
            for net in self.messages:
                n = v.shape[1]
                pair = torch.cat(
                    (
                        v[:, :, None, :].expand(-1, -1, n, -1),
                        v[:, None, :, :].expand(-1, n, -1, -1),
                    ),
                    dim=-1,
                )
                msg = net(pair)
                weights = (msg[..., 0] + logw[:, None, :]).softmax(dim=-1)
                v = v + (weights[..., None] * msg[..., 1:]).sum(dim=2)
            weights = (self.pool(v).squeeze(-1) + logw).softmax(dim=-1)
            return self.readout((v * weights[:, :, None]).sum(dim=1))

    ids = [r["id"] for r in rows]
    spec = [features(r["formula"], r["sites"])[1:] for r in rows]
    size = max(np.count_nonzero(x) for x in spec)
    z = np.zeros((len(ids), size), int)
    w = np.zeros_like(z, dtype=float)
    for i, x in enumerate(spec):
        active = np.flatnonzero(x)
        z[i, : len(active)] = active + 1
        w[i, : len(active)] = x[active]
    z = torch.tensor(z)
    w = torch.tensor(w, dtype=torch.float32)
    tr = {r["id"]: r for r in training}
    groups = {r["id"]: r["group"] for r in rows}
    y = torch.tensor(
        [tr[u]["y"][:3] if u in tr else [0] * 3 for u in ids], dtype=torch.float32
    )
    temp = torch.tensor(
        [
            np.log1p(float(tr[u]["kelvin"]))
            if u in tr and tr[u]["kelvin"] is not None
            else 0.0
            for u in ids
        ],
        dtype=torch.float32,
    )
    measured = torch.tensor([u in tr and tr[u]["kelvin"] is not None for u in ids])

    def fold(g):
        return int(hashlib.sha256(g.encode()).hexdigest(), 16) % 5

    predictions = {}
    for held_fold in (*range(5), None):
        train = [
            i for i, u in enumerate(ids) if u in tr and fold(groups[u]) != held_fold
        ]
        test = [
            i
            for i, u in enumerate(ids)
            if (
                u not in tr
                if held_fold is None
                else u in tr and fold(groups[u]) == held_fold
            )
        ]
        if not test:
            continue
        if not train:
            raise ValueError("No disjoint development group for graph fitting")
        ng = Counter(groups[ids[i]] for i in train)
        weight = torch.tensor(
            [1 / ng[groups[ids[i]]] for i in train], dtype=torch.float32
        )
        weight /= weight.sum()
        ensemble = []
        for seed in (4401, 4402, 4403):
            torch.manual_seed(seed)
            model = Network()
            opt = torch.optim.AdamW(model.parameters(), lr=0.008)
            for _ in range(32):
                pred = model(z[train], w[train])
                loss = (
                    nn.functional.binary_cross_entropy_with_logits(
                        pred[:, :3], y[train], reduction="none"
                    ).mean(1)
                    * weight
                ).sum()
                valid = measured[train]
                if valid.any():
                    wt = weight[valid]
                    loss += (
                        ((pred[valid, 3] - temp[train][valid]) ** 2) * wt
                    ).sum() / wt.sum()
                opt.zero_grad()
                loss.backward()
                opt.step()
            with torch.no_grad():
                p = model(z[test], w[test])
                ensemble.append(
                    torch.cat(
                        (p[:, :3].sigmoid(), p[:, 3:].clamp(0, 6).expm1()), dim=1
                    ).numpy()
                )
        arr = np.stack(ensemble)
        for i, mean, std in zip(test, arr.mean(axis=0), arr.std(axis=0), strict=True):
            predictions[ids[i]] = list(map(float, mean)) + [float(std[-1])]
    if len(predictions) != len(ids):
        raise ValueError("Missing cross-fitted composition predictions")
    return predictions
