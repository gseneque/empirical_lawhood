# SPDX-License-Identifier: CC-BY-4.0
"""Read the original AiiDA node, group and link identities without importing a new database."""
import json
import sqlite3
from collections import Counter


def database(source, kind):
    path = source / ("aiida-" + kind) / "db.sqlite3"
    return sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)


def node(row):
    pk, uuid, attrs, extras, repository = row
    return dict(pk=pk, uuid=uuid, attrs=json.loads(attrs), extras=json.loads(extras),
                files=json.loads(repository).get("o", {}))


FIELDS = "n.id,n.uuid,n.attributes,n.extras,n.repository_metadata"


def group(db, name):
    statement = f"""SELECT {FIELDS} FROM db_dbgroup g JOIN db_dbgroup_dbnodes m ON m.dbgroup_id=g.id
        JOIN db_dbnode n ON n.id=m.dbnode_id WHERE g.label=? ORDER BY n.id"""
    return [node(r) for r in db.execute(statement, (name,))]


def linked(db, pk, direction, types):
    if direction == "out":
        first, second = "input_id", "output_id"
    elif direction == "in":
        first, second = "output_id", "input_id"
    else:
        raise ValueError(direction)
    marks = ",".join("?" for _ in types)
    statement = f"""SELECT l.label,{FIELDS} FROM db_dblink l JOIN db_dbnode n
        ON n.id=l.{second} WHERE l.{first}=? AND l.type IN ({marks}) ORDER BY n.id"""
    return [(r[0], node(r[1:])) for r in db.execute(statement, (pk, *types))]


def outputs(db, pk):
    return dict(linked(db, pk, "out", ("create", "return")))


def inputs(db, pk):
    return dict(linked(db, pk, "in", ("input_calc", "input_work")))


def source_id(item):
    extras = item["extras"]
    return str(extras.get("source_db","")).upper(), str(extras.get("source_id",""))


def structure_formula(item):
    name=item["extras"].get("formula_hill")
    if name:
        return name
    attrs=item["attrs"]
    symbols={k["name"]:k["symbols"][0] for k in attrs["kinds"] if len(k["symbols"])==1 and k["weights"]==[1.0]}
    counts=Counter(symbols[site["kind_name"]] for site in attrs["sites"])
    return "".join(el+(str(n) if n!=1 else "") for el,n in sorted(counts.items()))
