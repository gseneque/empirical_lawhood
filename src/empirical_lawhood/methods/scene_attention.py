# SPDX-License-Identifier: MPL-2.0
"""Reserve one existing scene tenure for its newly nominated receiver question."""

from empirical_lawhood.methods.online_el import _key
from empirical_lawhood.methods.online_graining import SituatedAgenda
from empirical_lawhood.methods.online_receivers import (
    LEASE_SECONDS,
    MAX_BLIND_SECONDS,
    expressions,
    scope,
)


class QuestionSceneAgenda(SituatedAgenda):
    def __init__(self, saved, evidence):
        super().__init__(saved)
        self.lease = saved.get("scene_lease")
        self.evidence = evidence

    def state(self):
        return {**super().state(), "scene_lease": self.lease}

    def release(self, reason):
        if self.lease is not None:
            self.evidence("scene-lease-ended", lease=self.lease.copy(), reason=reason)
            self.lease = None

    def interrupt(self, record, reason):
        self.release(str(reason))
        super().interrupt(record, reason)

    def frame(self, current, previous, records):
        lease = self.lease
        if lease and float(current["source_time"]) >= float(lease["until"]):
            self.release("source-time-limit")
        elif (
            lease
            and lease["question"] not in self.questions
            and lease["question"] not in self.waiting
        ):
            self.release("question-left-agenda")
        frame = super().frame(current, previous, records)
        if self.lease:
            pair = self.relative_sources.get(self.lease["source"])
            if (
                not pair
                or float(current["source_time"]) - float(pair[3]["source_time"])
                > MAX_BLIND_SECONDS
            ):
                self.release("row-or-fresh-frontier-lost")
            elif (
                self.lease["question"] not in self.questions
                and self.lease["question"] not in self.waiting
            ):
                self.release("question-left-agenda")
        return frame

    def rotation_victim(self, collection, tracked):
        normal = super().rotation_victim(collection, tracked)
        lease = self.lease
        if not lease or (collection, normal, tracked[normal]["birth"]) != (
            lease["collection"],
            lease["row_key"],
            lease["birth"],
        ):
            return normal
        other = min(
            (k for k in tracked if k != normal), key=lambda k: (tracked[k]["birth"], k)
        )
        self.evidence(
            "scene-rotation-changed",
            question=lease["question"],
            source=lease["source"],
            collection=collection,
            retained=normal,
            retained_birth=lease["birth"],
            displaced=other,
            displaced_birth=tracked[other]["birth"],
        )
        return other

    def offer_horizon(self, receiver, origin, horizon, current, record):
        key = "receiver." + _key([scope(current), receiver, horizon])
        new = key not in self.questions and key not in self.waiting
        super().offer_horizon(receiver, origin, horizon, current, record)
        if not new or key not in self.questions and key not in self.waiting:
            return
        for term in expressions(receiver):
            source = term["source"]
            pair = self.relative_sources.get(source)
            if (
                not pair
                or float(current["source_time"]) - float(pair[3]["source_time"])
                > MAX_BLIND_SECONDS
            ):
                continue
            if self.lease:
                self.evidence(
                    "scene-lease-busy",
                    question=key,
                    source=source,
                    owner=self.lease["question"],
                )
                return
            collection, row_key, birth, _ = source.rsplit(".", 3)
            self.lease = {
                "question": key,
                "source": source,
                "collection": collection,
                "row_key": row_key,
                "birth": int(birth),
                "frontier": pair[3],
                "scope": scope(current),
                "until": repr(float(current["source_time"]) + LEASE_SECONDS),
                "trial": None,
            }
            self.evidence("scene-lease-nominated", lease=self.lease.copy())
            return

    def selected(self, plan):
        if (
            not self.lease
            or self.lease["question"] != plan["question_id"]
            or self.lease["trial"]
        ):
            return
        terms = list(expressions(plan["receiver"]))
        if plan.get("second_stage_rule"):
            terms.append(plan["second_stage_rule"]["predicate"])
        if self.lease["source"] in {t["source"] for t in terms}:
            self.lease["trial"] = plan["id"]
            self.evidence("scene-lease-used", lease=self.lease.copy())
