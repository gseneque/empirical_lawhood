# SPDX-License-Identifier: MPL-2.0
"""Decode one original preparation-window per row, with explicit common-condition and censoring fields."""
import csv
from decimal import Decimal
import io

from empirical_lawhood.domains.rubisco.archive_investigations.specificity import Interval, mixed_product_specificity


def parse_paired_products(payload):
    records = []
    seen = set()
    for row in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline="")):
        key = tuple(row[k] for k in ("study","material","parent","preparation","aliquot","window"))
        condition = tuple(row[k] for k in ("free_co2_uM","free_o2_uM","rubp_mM","temperature_c","activation"))
        if key in seen or not all(key+condition):
            raise ValueError("Expected distinct, source-identified preparation windows")
        seen.add(key)
        def bounds(channel):
            a,b = (row[channel+"_"+edge] for edge in ("low","high"))
            return None if a=="" else Interval(Decimal(a), Decimal(b) if b else None)
        eligible = (row["oxygen_origin"]=="measured-product" and row["blank_id"] and row["calibration_id"]
                    and row["product_unit"]=="umol" and row["active_sites_umol"])
        specificity = None
        if eligible:
            specificity = mixed_product_specificity(bounds("pga"), bounds("pgly"), Decimal(condition[0]),
                Decimal(condition[1]), Decimal(row["duration_s"]), Decimal(row["active_sites_umol"]))
        records.append((key, condition, row["blank_id"], row["calibration_id"], specificity))
    return records


def paired_preparation_ratios(payload):
    """Retain shared-control dependence when several variants reference one measured parent window.

    Explicit matched block and parent preparation/aliquot/window fields are supplied by the lab.
    The result is one bounded specificity contrast per experimental unit. Repeated instruments or
    reused parent measurements supply no extra independent units.
    """
    from empirical_lawhood.domains.rubisco.archive_investigations.specificity import ratio
    rows=list(csv.DictReader(io.StringIO(payload.decode("utf-8-sig"),newline="")))
    reduced=parse_paired_products(payload)
    indexed={key:(condition,bound,row) for (key,condition,_,_,bound),row in zip(reduced,rows,strict=True)}
    contrasts=[]
    for (key,condition,_,_,value),row in zip(reduced,rows,strict=True):
        study,material,parent,*_=key
        if material==parent:
            continue
        block=row.get("matched_block")
        control=(study,parent,parent,row.get("parent_preparation"),row.get("parent_aliquot"),row.get("parent_window"))
        matched=indexed.get(control)
        bound=None
        if block and matched is not None and matched[0]==condition and matched[2].get("matched_block")==block:
            bound=ratio(value,matched[1])
        contrasts.append((key,control,block,bound))
    return tuple(contrasts)
