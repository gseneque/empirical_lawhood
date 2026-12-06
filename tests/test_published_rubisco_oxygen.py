# SPDX-License-Identifier: MPL-2.0
from dataclasses import replace
from decimal import Decimal as D

import pytest

from empirical_lawhood.domains.rubisco.published_oxygen import science
from empirical_lawhood.domains.rubisco.published_oxygen.records import Config, Pair, Sample, Source, SourcePanel
from empirical_lawhood.science.identity.provenance import ObjectIdentity


def test_product_channel_and_mass_normalization_are_preserved():
    src = Source("identified-original", "0"*64, "Table 1")
    wt = Sample("mueller.wt","WT","study","s^-1",D("12.3"),D("9"),D("149"),D("159"),D("1.4"),
                "derived-from-specificity","original setup","shared parent",src)
    edit = replace(wt, sample_id="mueller.h44n", turnover=D("9.8"), specificity=D("5.5"))
    pair = Pair(wt.sample_id,edit.sample_id,"single substitution")
    earlier = SourcePanel("panel.earlier",(wt,edit),(pair,))
    mass = replace(wt,units="umol h^-1 mg^-1")
    partial = replace(edit,units=mass.units,turnover=None)
    later = SourcePanel("panel.later",(mass,partial),(pair,))
    cfg = Config("forward",ObjectIdentity.from_record(earlier.panel_id,earlier),
                 ObjectIdentity.from_record(later.panel_id,later))
    first = science.forward(cfg,{"source":earlier})["product"]
    assert float(first.gas_results[0].oxygen_only_at_200) == pytest.approx(1.4*200/359,abs=1e-14)
    assert first.gas_results[0].oxygen_origin == "derived-from-specificity"
    with pytest.raises(ValueError, match="exact attributed source"):
        science.forward(cfg,{"source":later})
    observed = science.observe(replace(cfg,phase="observe"),{"source":later})["product"]
    assert all(v.oxygen_only_at_200 is None for v in observed.gas_results)
    assert observed.contrasts[0].rate_ratio is None
    assert observed.contrasts[0].joint_direction == "UNEVALUABLE"
