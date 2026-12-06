# SPDX-License-Identifier: MPL-2.0
"""Scientific replay of the v14 world builder, policy, receiver and adjudicator."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib
import subprocess
import sys
from time import monotonic, process_time

from sources import (
    CONFIG,
    FROZEN,
    RUN,
    historical_source,
    digest,
    git_bytes,
    guard,
    record,
    save,
    table,
)

HIST = RUN / "historical"
ARCHIVE = RUN / "sources/frozen-icf-src.zip"
IMPLEMENTATION = "e4158897664aa9316bbfd580c18d6da121ab322af3f06695c4082cddd55c7f63"
POLICIES = (
    "botorch_discrete_ucb",
    "greedy_scalar_ensemble",
    "local_law_boundary",
    "maximin",
    "stratified_random",
)


def load_source():
    guard()
    # Read a package archive from the sibling object database without switching either checkout.
    archive = subprocess.check_output(
        ["git", "-C", str(historical_source()), "archive", "--format=zip", FROZEN, "src/icf_yolo"]
    )
    save(ARCHIVE, archive)
    sys.path[:0] = [str(ARCHIVE) + "/src", str(RUN / "runtime/bo-site")]


def configs():
    from icf_yolo.adapters.reference_worlds.material_family_discovery import (
        descriptors as d,
    )

    def get(name):
        return git_bytes(CONFIG + "/" + name + ".json")

    family = d.decode_family_config(get("evaluation_phase_disjoint_v3"))
    adj = d.decode_adjudication_config(get("evaluation_phase_disjoint_v3_adjudication"))
    policies = {
        name: d.decode_policy_config(get("policies/" + name)) for name in POLICIES
    }
    if (
        family.fingerprint()
        != "77bbf4977a5f24e5f838d7ef94627fb37e3b4e401215cf4997567e470946d8c8"
        or adj.fingerprint()
        != "f5ea3adbfad314f2156b1eef3f1e70a61674c7c11b903e1ca722c68ebdacc255"
    ):
        raise ValueError("Historical config lock differs")
    return family, adj, policies


def prepare():
    from icf_yolo.adapters.reference_worlds import material_family_discovery as sc
    from icf_yolo.adapters.reference_worlds.material_family_discovery import (
        codecs,
        composition,
        descriptors as d,
        protocol,
        workflow,
    )

    version = composition.sc_implementation_sha256(
        {p: git_bytes(p) for p in sc.SC_IMPLEMENTATION_SOURCE_CLOSURE_PATHS}
    )
    if version != IMPLEMENTATION:
        raise ValueError("Changed v14 producing implementation")
    fam, adj, policies = configs()
    manifest = d.decode_source_manifest(git_bytes(CONFIG + "/source_manifest.json"))
    qual = d.decode_source_qualification(
        git_bytes(CONFIG + "/source_qualification.json")
    )
    reader = sc.HeldMaterialFamilySource(
        source_root=RUN / "sources/nims", manifest=manifest
    )
    for obj in manifest.objects:
        reader.verify(obj)
    o_and_m = next(o for o in manifest.objects if o.role_id == "data.nims-o-and-m")
    with reader.open(o_and_m.object_id) as stream:
        _, rows = sc.parse_nims_supercon(stream)
        corpus = sc.build_material_corpus(
            rows=rows,
            source_manifest_sha256=manifest.fingerprint(),
            qualified_object_ids=tuple(o.object_id for o in manifest.objects),
            o_and_m_row_count=qual.o_and_m_row_count,
            organic_row_count=qual.organic_row_count,
        )
    if corpus.qualification != qual:
        raise ValueError("Different corpus qualification")
    # Preserve the exact worker boundary, including the historical float32 feature encoding.
    raw = codecs.encode_material_corpus(corpus)
    corpus = codecs.decode_material_corpus(raw, qualification=qual)
    ready = workflow.qualify_corpus_binding(
        manifest=manifest, qualification=qual, corpus=corpus
    )
    inventory = []
    for wc in protocol.world_configs(fam):
        world, eligible, truth = workflow.build_world_artifacts(
            corpus=corpus, family_config=fam, world_config=wc, source_ready=ready
        )
        directory = HIST / "worlds" / world.world_id
        save(directory / "manifest.json", world.canonical_bytes())
        save(directory / "selector.arrow", eligible)
        save(directory / "evaluator.arrow", truth)
        inventory.append(
            dict(
                world=world.world_id,
                family=wc.family_id,
                eligible=world.eligible_candidate_count,
                initial=world.initial_label_count,
                universe=world.candidate_universe_sha256,
                sealed=hashlib.sha256(truth).hexdigest(),
            )
        )
    table(HIST / "worlds.csv", inventory)
    record(
        HIST / "reconstruction.json",
        dict(
            producing_revision=FROZEN,
            implementation_sha256=version,
            package_zip=digest(ARCHIVE),
            corpus_payload=hashlib.sha256(raw).hexdigest(),
            source_ready=ready.fingerprint(),
            config=fam.fingerprint(),
            adjudication=adj.fingerprint(),
            policies={n: p.fingerprint() for n, p in policies.items()},
        ),
    )


def typed(path, cls):
    from icf_yolo.kernel.decoding import decode_canonical_bytes

    return decode_canonical_bytes(path.read_bytes(), cls, maximum_bytes=12 * 1024**2)


def replay(task):
    from icf_yolo.adapters.reference_worlds.material_family_discovery import (
        codecs,
        records,
        workflow,
    )

    folder, name = task
    out = HIST / "plays" / folder.name / name
    if (out / "timing.json").exists():
        return
    start, cpu = monotonic(), process_time()
    world = typed(folder / "manifest.json", records.SCWorldManifest)
    payload = (folder / "selector.arrow").read_bytes()
    truth = codecs.decode_world_truth((folder / "evaluator.arrow").read_bytes())
    _, _, policies = configs()
    config = policies[name]
    # Both original functions decode the same immutable table. Share only that decoding.
    workflow.decode_world_policy = lru_cache(maxsize=1)(codecs.decode_world_policy)
    prefix = None
    for round_index in range(10):
        decision = workflow.select_committed_batch(
            world=world,
            policy_payload=payload,
            policy=config,
            prior=prefix,
            round_index=round_index,
        )
        prefix = workflow.reveal_committed_batch(
            world=world,
            policy_payload=payload,
            truth=truth,
            policy=config,
            decision=decision,
            prior=prefix,
        )
    evaluation, history = workflow.evaluate_world_policy(
        world=world, truth=truth, prefix=prefix
    )
    save(out / "evaluation.json", evaluation.canonical_bytes())
    save(out / "history.arrow", history)
    save(out / "prefix.json", prefix.canonical_bytes())
    record(
        out / "timing.json",
        dict(cpu_s=process_time() - cpu, wall_s=monotonic() - start),
    )
    print(folder.name, name, prefix.terminal_kind.value, flush=True)


def adjudicate():
    from icf_yolo.adapters.reference_worlds.material_family_discovery import (
        records,
        workflow,
    )

    fam, adj, policies = configs()
    evaluations = tuple(
        typed(p, records.SCWorldPolicyEvaluation)
        for p in sorted((HIST / "plays").glob("*/*/evaluation.json"))
    )
    result = workflow.adjudicate_phase(
        family_config=fam,
        adjudication_config=adj,
        policies=tuple(policies.values()),
        evaluations=evaluations,
        truth_control=workflow.evaluate_truth_controls(policies["local_law_boundary"]),
    )
    save(HIST / "phase-adjudication.json", result.canonical_bytes())
    save(HIST / "phase-closeout.json", workflow.close_phase(result).canonical_bytes())
    print(
        "adjudication",
        digest(HIST / "phase-adjudication.json"),
        "closeout",
        digest(HIST / "phase-closeout.json"),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=["prepare", "replay", "score"])
    ap.add_argument("--policies", nargs="+", choices=POLICIES, default=POLICIES)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--shard", type=int)
    args = ap.parse_args()
    load_source()
    if args.stage == "prepare":
        prepare()
    elif args.stage == "replay":
        if args.shard is None:

            def worker(index):
                subprocess.run(
                    [
                        sys.executable,
                        __file__,
                        "replay",
                        "--workers",
                        str(args.workers),
                        "--shard",
                        str(index),
                        "--policies",
                        *args.policies,
                    ],
                    check=True,
                )

            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                list(pool.map(worker, range(args.workers)))
        else:
            tasks = [
                (p, n)
                for p in sorted((HIST / "worlds").iterdir())
                for n in args.policies
            ]
            for task in tasks[args.shard :: args.workers]:
                replay(task)
    else:
        adjudicate()
