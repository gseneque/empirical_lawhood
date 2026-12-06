# SPDX-License-Identifier: MPL-2.0
"""Explicitly synthetic shared-purchase accounting example; no measured claim."""
from decimal import Decimal as D

from empirical_lawhood.methods.equal_service.extension import (
    Acquisition, ComparisonConfig, Delivery, METRICS, MeasuredCost,
    MetricBound, PairedCase, PolicyRequest, Service,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity


def ref(name):
    from hashlib import sha256
    return ObjectIdentity(name, "empirical-lawhood/test/observed-source", "1.0.0", sha256(name.encode()).hexdigest())


def example_comparison():
    service = Service("service.joint", "receiver.joint", ("i95m.met1", "i95m.val1", "wt.met1", "wt.val1"),
        ("source.common",), ("log-s", "log-t"), (D(".068"), D(".320")), D(".95"), D(1), "stop.joint", "QUANTITATIVE_FORECAST")
    # First-use deliveries have no policy-specific reused acquisitions.
    delivery = tuple(Delivery(p, ref("assessment." + p), True, (D(".01"), D(".1")), D(1), D(".95"), "DELIVERED", overhead=Acquisition("overhead." + p, "overhead-result." + p, 20, ref("overhead-cost." + p), tuple(MeasuredCost(m, D(0)) for m in METRICS), "RETURNED"), reused_acquisition_ids=())
                     for p in ("policy.el", "policy.reference"))
    cases = (PairedCase("case.first", "root.one", 1, 0, service, delivery),)
    acq = tuple(Acquisition(a, "result." + a, 10, ref("cost." + a),
        tuple(MeasuredCost(m, D(value)) for m in METRICS), "RETURNED") for a, value in (("acq.common", 2), ("acq.extra", 3)))
    requests = (PolicyRequest("request.el", "case.first", "policy.el", 1, (), ("acq.common",), (), None, ref("issue.el")),
                PolicyRequest("request.reference", "case.first", "policy.reference", 1, (), ("acq.common", "acq.extra"), (), None, ref("issue.reference")))
    return ComparisonConfig("comparison.test", "clock.ordered-events", ("policy.el", "policy.reference"), (), cases,
        acq, requests, tuple(MetricBound(m, None) for m in METRICS), evidence_scope="EXPOSED_TEST_FIXTURE")
