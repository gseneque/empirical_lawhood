# SPDX-License-Identifier: MPL-2.0
"""Independent native joins for the E16 closeout."""

import io
import json

from empirical_lawhood.api.quake_series import succession_closeout as reader


def test_attempt_at_an_unchanged_detent_keeps_effective_writer(tmp_path, monkeypatch):
    raw = tmp_path / "raw-A1.00001.chunk.zst"
    raw.touch()
    state = dict(
        channel="client_state",
        sequence=7,
        server_time=3.0,
        ordinary_scene=dict(entities_complete=True, entities=[[9, 0, -34, 0]]),
    )
    stroke = b"2 1.0 1000 0 1 1 0 2 3\n5 2.0 2000 0 1 1 0 2 3\n"

    def stream(path):
        if path == raw:
            return io.BytesIO(b"3000 " + json.dumps(state).encode() + b"\n")
        return io.BytesIO(stroke)

    monkeypatch.setattr(reader, "opened", stream)
    spec = dict(kind="static", side=0, initial=dict(pin0=0, pin1=0))
    tr = dict(
        choice="r.3",
        medium="working pin",
        coordinate="t9.1",
        before_personal_feedback=True,
        completed=["r.4"],
        question={},
    )
    ev = [
        dict(kind="entry", role="A", person="E"),
        dict(kind="typed-scene", person="E", handles={"9": "t9"}),
    ]
    for n, t in enumerate([1.0, 2.0, 3.0], 1):
        op = "u2" if n < 3 else "u0"
        ev.extend(
            [
                dict(
                    kind="choice",
                    decision=dict(id=f"r.{n}", act=op),
                    person="E",
                    role="A",
                    state_seq=7,
                    commit_ns=3010,
                    obs=dict(objects={"t9.1": -5}),
                ),
                dict(
                    kind="outcome",
                    choice=f"r.{n}",
                    result=dict(ok=True, applied=t - 0.02, end_server=t + 0.02),
                ),
            ]
        )
    ticks = [dict(time=3.0, frame=7, p00=9, p01=10, pin0=1, pin1=0)]
    result = reader.material_evidence(
        tmp_path, spec, dict(material=dict(traces=[tr])), ev, ticks
    )
    assert result[0]["last_effective_writer"]["choice"] == "r.1"
    assert result[0]["packet"] == 7 and not result[0]["inherited_writer"]


def test_positive_ordinary_endpoint_can_have_unresolved_native_supplier(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(reader, "native_moves", lambda d: {})
    chain = dict(preparation="a.9", release="a.10", receiver=False)
    ev = [
        dict(
            kind="choice",
            decision=dict(id="a.9", act="q"),
            request=dict(world_instance="w", body_generation=2, request_sequence=9),
        )
    ]
    r = reader.source_evidence(tmp_path, dict(chains=[chain]), ev, [])
    assert r == [
        dict(
            preparation="a.9",
            release="a.10",
            native_source=None,
            disposition="other or unresolved physical supplier",
            ordinary_endpoint=False,
        )
    ]
