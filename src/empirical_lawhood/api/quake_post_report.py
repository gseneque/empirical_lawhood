# SPDX-License-Identifier: MPL-2.0
"""Render the published post-encounter results without access to the recorder."""


def render(manifest, result):
    def entries(items):
        return (
            ", ".join(f"{k} {v:,}" for k, v in sorted(items.items())) or "none observed"
        )

    def value(v):
        return "unavailable" if v is None else f"{v:.6g}"

    selection = manifest["selection"]
    inquiries, motion = result["inquiries"], result["motion"]
    lines = [
        f"# Scientific readout for {manifest['encounter']}",
        "",
        "This report describes one dependent worldline.",
        f"The selected primary sequence ends at {result['last_primary_sequence']:,}.",
        "Use the evidence database to trace each assigned outcome to its original publication.",
        "",
        f"Producer `{manifest['source_commit']}` · Participant `{manifest['organization']}` · Storage `{selection['format']}`.",
        "",
        "## Worldline and delivery",
        "",
        f"The recorder published {result['segments']:,} primary segments across {result['epochs']:,} administrative epochs.",
        f"The client states identify {result['body_count']:,} scoped bodies. The recorder marked {len(result['gap_markers'])} gaps.",
        f"The checkpoints attest {result['delivered']:,} deliveries to the participant. Assistance can mask a delivered input.",
        "",
        f"Primary inputs include {entries(result['inputs'])}.",
        f"Masked inputs include {entries(result['masked_inputs'])}.",
        "",
        "| Origin | Assigned requests | First ordered terminal outcome |",
        "| --- | ---: | --- |",
    ]
    for origin, n in sorted(result["requests"].items()):
        lines.append(
            f"| {origin} | {n:,} | {entries(result['terminal_dispositions'][origin])} |"
        )
    opportunity = result["opportunities"]
    lines.extend(
        [
            "",
            "Decision opportunities were unavailable in this profile."
            if opportunity is None
            else f"The decision record contains {sum(opportunity.values()):,} opportunities. It reports {entries(opportunity)}.",
            "",
            "Participant choices by quarter of the primary sequence use signed control coordinates and ordinary command verbs. Each issued request counts once.",
            "",
            "| Primary cutoff | Issued | Positive dose | Distinct patterns | Most frequent pattern (requests) |",
            "| --- | ---: | ---: | ---: | --- |",
        ]
    )
    for w in result["action_repertoire"]:
        leader = w["most_frequent"][0] if w["most_frequent"] else None
        lines.append(
            f"| {w['from_cutoff']:,}–{w['through_cutoff']:,} | {w['assigned']:,} | {w['positive_dose']:,} | {w['distinct_patterns']} | "
            + (f"`{leader[0]}` ({leader[1]}) |" if leader else "— |")
        )
    lines.extend(
        [
            "",
            "## EL response at the measured exposure",
            "",
            "Each row groups issued scalar forecasts for one receiver. Errors are mean absolute differences between forecast and observed increments on admitted contacts.",
            "Positions use Quake units, velocities use Quake units per second and angles use degrees. Other channels use their instrument units.",
            "",
            "| Receiver | Issued | Unassessed | Outside support | Admitted | Participant | Persistence | Investigator comparator (cases) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for channel, row in sorted(
        result["forecasts"]["receivers"].items(), key=lambda pair: int(pair[0][1:])
    ):
        comparator = (
            f"{row['baseline']} {value(row['mean_baseline_error'])} ({row['baseline_cases']})"
            if row["baseline"]
            else "unavailable"
        )
        lines.append(
            f"| {channel} | {row['assigned']} | {row['dispositions'].get('unassessed', 0)} | {row['dispositions'].get('outside support', 0)} | "
            f"{row['admitted']} | {value(row['mean_actor_error'])} | {value(row['mean_persistence_error'])} | "
            f"{comparator} |"
        )
    lines.extend(
        [
            "",
            "Nominal angular gain describes the inherited body. A movement receiver also depends on the game and the client prediction.",
            (
                "The participant's instrument predates paired forecast selection."
                if result["forecasts"]["paired_cases"] is None
                else f"Sealed alternatives had common support on {result['forecasts']['paired_cases']:,} contacts. Their outcomes were {entries(result['forecasts']['alternative_outcomes'])}."
            ),
            "",
            "## IGUS questions, observation and use",
            "",
            "| Trial mode | Assigned | Dispositions |",
            "| --- | ---: | --- |",
        ]
    )
    for mode, counts in sorted(inquiries["trial_dispositions"].items()):
        lines.append(f"| {mode} | {sum(counts.values())} | {entries(counts)} |")
    lines += [
        "",
        "| Received collection at issue | All required tracks fresh | Scored | Selected |",
        "| --- | --- | ---: | ---: |",
    ]
    for cell in inquiries["scene_cells"]:
        lines.append(
            f"| {cell['membership']} | {cell['fresh']} | {cell['scored']} | {cell['selected']} |"
        )
    if not inquiries["scene_cells"]:
        lines.append("| No selected relative receiver in this prefix | — | — | — |")
        if not inquiries["scene_profile_available"]:
            lines += [
                "",
                "This profile predates the situated relative-scene instrument.",
            ]
    lines += [
        "",
        "A scored scene trial records an occurrence or an observed absence. An unavailable coordinate can prevent either assessment.",
    ]
    operands = inquiries["outcome_operands"]
    if operands["assigned_terms"]:
        lines.append(
            f"The participant assigned {operands['assigned_terms']:,} relative terms. Its outcome observations gave {entries(operands['dispositions'])}."
        )
        sample = operands["first_both_moved"]
        if sample:
            delta = sample["delta"]
            lines.append(
                f"The first occurrence with changes in both positions was `{sample['trial']}`, selected at {sample['cutoff']:,}. "
                f"Between outcome inputs {sample['before']:,} and {sample['after']:,}, the received other moved {value(delta['other_received'])} "
                f"and the predicted self moved {value(delta['self_predicted'])} along the selected axis. The relative change was {value(delta['relative'])} Quake units."
            )
    supply = result["condition_supply"]
    if supply["event_consumer_dispositions"]:
        lines.append(
            f"Event procedures selected a separate consumer. Its outcomes were {entries(supply['event_consumer_dispositions'])}."
        )
    for purpose, counts in sorted(supply["numerical_dispositions"].items()):
        lines.append(f"Numerical {purpose} outcomes were {entries(counts)}.")
    routes = inquiries["return_routes"]
    if routes is None:
        lines.append("This participant profile predates the reserved-return rule.")
    else:
        lines += [
            f"The participant reserved {routes['reserved']} prerequisites and measured {routes['measured']} for return.",
            f"The originating questions used {sum(routes['used_outcomes'].values())}. Their outcomes were {entries(routes['used_outcomes'])}.",
            f"The recorded route endings were {entries(routes['endings'])}.",
        ]
    if result["one_decision_replays"]:
        lines += [
            "",
            "| Rule changed at the factual cutoff | Selected | Factual choice reproduced | Immediate contact changed |",
            "| --- | ---: | ---: | ---: |",
        ]
        for rule, counts in sorted(result["one_decision_replays"].items()):
            lines.append(
                f"| {rule} | {counts['selected']} | {counts.get('reproduced', 0)} | {counts.get('changed_contact', 0)} |"
            )
    omission = inquiries["omission"]
    lines += [""]
    if omission is None:
        lines.append("This profile has no live component-omission readout.")
    else:
        lines += [
            f"The participant nominated {omission['nominated']} component inquiries and assigned {omission['assigned']} arms.",
            f"The exposure rule admitted **{omission['matched_pairs']} matched pairs**. Pair dispositions were {entries(omission['pair_dispositions'])}.",
            "A one-choice replay measures a change in the immediate proposal. A claim about an alternative world response needs another exposure.",
        ]
    lines += [
        "",
        "## Game motion and investigator evidence",
        "",
        f"The investigator selected {motion['assigned']} disjoint descending windows. Dispositions were {entries(motion['dispositions'])}.",
        "The receiver is client-predicted height 0.250–0.275 represented seconds later. Other actors and subsequent controls continue to act.",
        "",
        "| Complete windows | Count | Persistence | Starting velocity | Nominal gravity |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for label, k in (
        ("All", "complete"),
        ("Ending at zero vertical speed", "endpoint_zero"),
        ("Ending at another speed", "endpoint_nonzero"),
    ):
        row = motion[k]
        e = row["mean_absolute_quake_units"] or {}
        lines.append(
            f"| {label} | {row['count']} | {value(e.get('persistence'))} | {value(e.get('velocity'))} | {value(e.get('gravity'))} |"
        )
    lines += [
        "",
        "Ending speed is a retrospective classification. The following forecasts use only observations available at the start.",
        "",
        "| Extra measurement | Complete opportunities | Common cases | Closer / equal / worse | Mean error reduction (Quake units) |",
        "| --- | ---: | ---: | --- | ---: |",
    ]
    for label, k in (
        ("Earlier velocity against constant velocity", "earlier_velocity"),
        ("Local stopping height against gravity", "stopping_height"),
        (
            "Local stopping height in the later evaluation period",
            "forward_stopping_height",
        ),
    ):
        row = motion[k]
        lines.append(
            f"| {label} | {row['assigned_complete']} | {row['count']} | {row['closer']} / {row['equal']} / {row['worse']} | {value(row['mean_absolute_error_reduction'])} |"
        )
    lines += [
        "",
        f"Local stopping-height support was {entries(motion['stop_support'])}. A remembered stopping height is an observed coordinate.",
        "Floor contact at a particular integration step requires a native collision witness.",
        "",
    ]
    demo, log = result["native"]["demo"], result["native"]["server_log"]
    if demo["status"] == "verified":
        lines.append(
            f"The {demo['scope']} contains {demo['complete_frames']:,} complete frames and {demo['matching_world_guards']:,} matching world markers."
        )
        lines.append(
            f"Weapon-counter changes by native code were {entries(demo['weapon_counter_changes'])}."
        )
        lines.append(
            f"Changes with matching participant user and guard brackets were {entries(demo['participant_counter_changes'])}."
        )
        contacts = demo["first_positive_attack_by_weapon"]
        if contacts:
            lines += [
                "",
                "First participant counter record per weapon bracketed to an attack with positive measured dose.",
                "",
                "| Native weapon | Request | Dose (ms) | Participant trial | Outcome | Living body height range |",
                "| --- | --- | ---: | --- | --- | --- |",
            ]
            for weapon, contact in sorted(contacts.items()):
                body = contact["living_body"]
                lines.append(
                    f"| {weapon} | `{contact['id']}` | {contact['server_applied_ms']} | {contact['trial'] or 'unavailable'} | "
                    f"{contact['trial_outcome'] or 'unavailable'} | {value(body['min_z'])}–{value(body['max_z'])} ({body['samples']:,} observations) |"
                )
    else:
        lines.append("Native demo coverage is unavailable for this selection.")
    if log.get("ordered_matching_prints") is not None:
        lines.append(
            f"The selected log prefix and demo contain {log['ordered_matching_prints']} exact print matches in order."
        )
    else:
        lines.append("No ordered log-to-demo match was measured.")
    if marks := result.get("public_marks"):
        lines += ["", "## Public marks", "", f"Ordinary observer {marks['observer']} recorded the following evidence.",
                  "", "| Evidence | Count |", "| --- | ---: |"]
        lines.extend(f"| {kind} | {n} |" for kind, n in sorted(marks["events"].items()))
        lines.append("The paired readout joins this cutoff with the other ordinary observer's selected prefix.")
    lines += [
        "",
        "## Evidence",
        "",
        "Read the manifest for producer and analyser identities, selection and SHA-256 digests.",
        "The SQLite ledger retains the original sequence, checkpoint, request and trial references.",
        "Counts describe this worldline. Physical necessity, gameplay purpose and frequencies across independently prepared worlds need other evidence.",
        "[Manifest](manifest.json) · [Scientific results](summary.json) · [Evidence database](evidence.sqlite3)",
        "",
    ]
    return "\n".join(lines)
