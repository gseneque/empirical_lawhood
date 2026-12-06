# SPDX-License-Identifier: MPL-2.0
"""Keep transport clocks and counterfactual replay on the investigator side."""

from time import monotonic_ns

from empirical_lawhood.methods.online_el import _canonical

from empirical_lawhood.adapters.quake.transfer_port import TransferPort


class ReceiptPort(TransferPort):
    def __init__(self, config):
        super().__init__(config)
        self.receipts = []
        self.context_read_ns = None
        self.workload = None
        if config.get("receipt_workload"):
            if not self.fixture:
                raise ValueError(
                    "populated load standards require disposable commissioning"
                )
            from empirical_lawhood.adapters.quake.receipt_workload import (
                PopulatedExchange,
            )

            self.workload = PopulatedExchange(self, config["receipt_workload"])

    def assignment(self, native, offset, mark):
        if self.workload and self.workload.ready:
            return self.workload.presentation(native, offset, mark)
        return super().assignment(native, offset, mark)

    def present(self, event, native, evidence):
        start = len(evidence)
        result = super().present(event, native, evidence)
        if self.workload:
            self.workload.delivered(event, evidence[start:])
        return result

    def reserve(self, authored, native, evidence):
        start = monotonic_ns()
        row = super().reserve(authored, native, evidence)
        evidence.append(
            {
                "kind": "public-mark-clock-reservation",
                "cutoff": authored["issue"],
                "begin_ns": start,
                "end_ns": monotonic_ns(),
                "assignment": row["seal"],
            }
        )
        if row.get("first_full_cells"):
            evidence.append(
                {
                    "kind": "public-mark-receipt-cell-review",
                    "cutoff": authored["issue"],
                    "review": row["first_full_cells"],
                }
            )
        return row

    def choose(self, actor, context, evidence, native):
        heard = actor.marks["heard"]
        free = bool(
            actor.current
            and actor.profile
            and not actor.trial
            and not actor.pending
            and not actor.next_joined
            and actor.current["sequence"] > actor.decision_after_sequence
            and context["contact_available"]
        )
        start = context["peer_issue_monotonic_ns"]
        selected = actor.propose(context)
        end = monotonic_ns()
        evidence.append(
            {
                "kind": "public-mark-clock-choice",
                "cutoff": actor.last_input_sequence,
                "begin_ns": start,
                "end_ns": end,
                "free": free,
                "heard": heard and heard["sequence"],
                "context_read_ns": self.context_read_ns,
            }
        )
        proof = ((selected or {}).get("scientific", {}).get("trial") or {}).get(
            "public_mark", {}
        )
        if heard and proof.get("role") == "recipient" and proof["heard"] == heard:
            evidence.append(
                {
                    "kind": "public-mark-replay-original",
                    "cutoff": actor.last_input_sequence,
                    "trial": selected["scientific"]["trial"]["id"],
                    "heard": heard["sequence"],
                    "context": {
                        k: native[k] for k in ("type", "channel", "input_view_angles")
                    },
                    "native_json": self.contact(selected, native),
                    "choice_ns": start,
                }
            )
        return selected

    def locate(self, event, native):
        super().locate(event, native)
        if native.get("channel") == "client_state":
            self.context_read_ns = event["channel_arrival_monotonic_ns"]
        if native.get("type") == "receipt" and native.get("request_id"):
            fields = (
                "request_id",
                "request_sequence",
                "status",
                "terminal",
                "reason",
                "client_time",
                "server_time",
                "receipt_monotonic_ns",
                "server_applied_ms",
                "ordinary_command_dispatched",
            )
            self.receipts.append(
                {
                    "kind": "public-mark-clock-native",
                    "cutoff": event["sequence"],
                    "read_ns": event["channel_arrival_monotonic_ns"],
                    **{k: native.get(k) for k in fields},
                }
            )

    def anchor(self, evidence):
        evidence.extend(self.receipts)
        self.receipts.clear()
        super().anchor(evidence)
        for i, entry in enumerate(evidence):
            if entry["kind"].startswith("public-mark-clock-") or entry["kind"] in (
                "public-mark-workload",
                "public-mark-replay-original",
            ):
                evidence[i] = _canonical(entry)
            if entry["kind"] in (
                "public-mark-transfer-receipt-forecast",
                "public-mark-transfer-receipt-assessed",
            ):
                for watch in (entry.get("witness_pair"), entry.get("gate")):
                    if watch:
                        for key in ("prior", "hit"):
                            watch[key + "_location"] = (
                                self.locations.get(watch[key]["seq"])
                                if watch[key]
                                else None
                            )
