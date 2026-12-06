# SPDX-License-Identifier: MPL-2.0
"""Issue blinded extension requests and retain each assigned model or archive return."""
import json

from empirical_lawhood.api.archive_service_inputs import digest, encode, prepare, selected, write

from empirical_lawhood.api.study_requests import study_source_checkout

PROJECT = study_source_checkout()
CONFIG = PROJECT / "configs/archive-service"


def frozen_reference(inputs, spec):
    raw = selected(inputs, spec["reference"]).read_bytes()
    if digest(raw) != spec["reference_sha256"]:
        raise ValueError("extension parent differs from its issued identity")
    return json.loads(raw)


def extension(domain, inputs, directory):
    cfg = json.loads((CONFIG / "extension-2026-12.json").read_bytes())
    spec = cfg[domain]
    directory.mkdir()
    write(directory / "request.json", encode({"scope": cfg["schema"], "domain": domain, "configuration": spec}))
    if domain == "rubisco":
        from empirical_lawhood.domains.rubisco.product_history_transfer import run
        result, observations = run(spec, frozen_reference(inputs, spec))
        write(directory / "observations.json", encode(observations))
    elif domain == "superconductivity":
        from empirical_lawhood.domains.materials.superconductivity.specimen_screen import blank_receipts, evaluate, issue
        source = json.loads((CONFIG / "december-2026.json").read_bytes())
        evidence = prepare(source, domain, inputs)
        roster = issue(evidence["payload"], spec)
        raw = encode(roster)
        write(directory / "issued-roster.json", raw)
        write(directory / "blinded-requests.json", encode(blank_receipts(roster, spec)))
        # Open the specimen register only after the irrevocable, outcome-free requests exist.
        result = evaluate(json.loads((directory / "issued-roster.json").read_bytes()), frozen_reference(inputs, spec), spec)
        result["issued_roster_sha256"] = digest(raw)
        result["source_table_sha256"] = evidence["source_sha256"]
    else:
        raise ValueError("unknown extension domain")
    write(directory / "result.json", encode(result))
