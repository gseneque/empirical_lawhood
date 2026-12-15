# SPDX-License-Identifier: MPL-2.0
"""CC1 fixed clocks, independent streams and signed assignment."""

from dataclasses import replace
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
import json

import numpy as np
from empirical_lawhood.science.records.decoding import decode_canonical_record
from ..six_matrix_response.parameter_history import MatrixParameterCoordinate

NOMINAL = "37828bbe1f0e322cabf1fd723f33b80c60c0a3e0cd6409e3f56ff242abe90896"
CLOCK = dict(
    alpha_x="0.6666666666666666666666666667",
    alpha_y="7.333333333333333333333333334",
    timestep="0.001",
    pulse="0.01",
    nominal=NOMINAL,
)
SPLITS = (
    dict(development=2, train=8, select=0, calibrate=2),
    dict(development=16, train=128, select=0, calibrate=32),
)


def validate(options, paired):
    expected = dict(CLOCK, held=options["held"])
    if paired:
        expected.update(splits=SPLITS[int(options["held"] == 128)])
    if options != expected or options["held"] not in ((4, 128) if paired else (2, 64)):
        raise ValueError("CC1 clock or split changed")


@lru_cache
def coordinate(temp=1):
    # Embedded canonical bytes let installed workers bind the E3 coordinate offline.
    if sha256(SOURCE).hexdigest() != NOMINAL or temp not in (1, 2):
        raise ValueError("CC1 nominal source or preparation bath changed")
    c = decode_canonical_record(json.loads(SOURCE), MatrixParameterCoordinate)
    if (c.target_x, c.target_y) != (
        Decimal(CLOCK["alpha_x"]),
        Decimal(CLOCK["alpha_y"]),
    ):
        raise ValueError("nominal target mismatch")
    name = f"matrix.cc1.v1.t{temp}"

    def view(v, grid):
        return replace(
            v,
            view_id=name + "." + grid,
            bath_temperature=Decimal(temp),
            stream_derivation_rule_id="matrix.cc1.purpose-sha256.v1",
        )

    return replace(
        c,
        coordinate_id=name + ".coordinate",
        clock_id="matrix.cc1.clock.v1",
        member=replace(c.member, member_id=name + ".member"),
        primary_view=view(c.primary_view, "primary"),
        fine_view=view(c.fine_view, "fine"),
        autonomous_ticks=0,
        observation_ticks=tuple(range(0, 257, 16)),
    )


def rng(root, purpose, tape=0):
    seed = sha256(f"cc1.v1/{root}/{purpose}/{tape}".encode("ascii")).digest()
    return np.random.Generator(np.random.PCG64DXSM(int.from_bytes(seed, "big")))


def fingerprint(**data):
    h = sha256()
    for key, value in sorted(data.items()):
        a = np.asarray(value)
        if a.dtype.kind not in "icbf" or not np.isfinite(a).all():
            raise ValueError("invalid CC1 array")
        h.update(f"{key}/{a.shape}/{a.dtype.str}/".encode())
        h.update(a.tobytes())
    return np.frombuffer(h.digest(), dtype="<i8")


def assignment(root, options):
    start = options["first_root"] + sum(options["splits"].values())
    if root < options["first_root"] or root >= start + options["held"]:
        raise ValueError("root outside CC1 allocation")
    if root < start:
        return 1, 0
    cell, j = divmod(root - start, options["held"] // 2)
    return cell + 1, int(
        rng(start, "assign", cell).permutation([-1, 1] * (options["held"] // 4))[j]
    )


SOURCE = b'{"schema":"empirical-lawhood/simulators/six-matrix-response/parameter-coordinate","value":{"autonomous_ticks":768,"clock_id":"matrix.e3.deanneal.nominal.clock","coordinate_id":"matrix.e3.deanneal.nominal.coordinate","decreasing_start":{"decimal":"8"},"family_id":"matrix-history.joint-decreasing-coupling","fine_view":{"schema":"empirical-lawhood/simulators/six-matrix-response/six-matrix-response-numerical-view","value":{"bath_temperature":{"decimal":"1"},"checkpoint_interval_steps":256,"friction_gamma":{"decimal":"1"},"integrator":"BAOAB_UNDERDAMPED_LANGEVIN","precision":"COMPLEX128","rng_algorithm":"numpy.pcg64dxsm","rng_version":"2.4.6","stream_derivation_rule_id":"matrix-history.numeric-purpose-sha256.v1","time_unit":"dimensionless-langevin-time","timestep":{"decimal":"0.0005"},"view_id":"matrix.e3.deanneal.nominal.fine"},"version":"1.0.0"},"initial_state_rule_id":"matrix-parameter-q2.four-family-initial.v1","member":{"schema":"empirical-lawhood/simulators/six-matrix-response/six-matrix-response-model-family-member","value":{"beta_rule":"PUBLISHED_DETERMINISTIC","cross_coupling_gamma":{"decimal":"1"},"mass_x":{"decimal":"0.5"},"mass_y":{"decimal":"0.5"},"member_id":"matrix.e3.deanneal.nominal.member"},"version":"1.0.0"},"observation_ticks":[0,16,32,48,64,80,96,112,128,144,160,176,192,208,224,240,256,272,288,304,320,336,352,368,384,400,416,432,448,464,480,496,512,528,544,560,576,592,608,624,640,656,672,688,704,720,736,752,768,784,800,816,832,848,864,880,896,912,928,944,960,976,992,1008,1024],"preparation_rule_id":"matrix-parameter-q2.four-family-coupling.v1","primary_view":{"schema":"empirical-lawhood/simulators/six-matrix-response/six-matrix-response-numerical-view","value":{"bath_temperature":{"decimal":"1"},"checkpoint_interval_steps":256,"friction_gamma":{"decimal":"1"},"integrator":"BAOAB_UNDERDAMPED_LANGEVIN","precision":"COMPLEX128","rng_algorithm":"numpy.pcg64dxsm","rng_version":"2.4.6","stream_derivation_rule_id":"matrix-history.numeric-purpose-sha256.v1","time_unit":"dimensionless-langevin-time","timestep":{"decimal":"0.001"},"view_id":"matrix.e3.deanneal.nominal.primary"},"version":"1.0.0"},"q":2,"ramp_ticks":256,"target_x":{"decimal":"0.6666666666666666666666666667"},"target_y":{"decimal":"7.333333333333333333333333334"}},"version":"1.0.0"}\n'
