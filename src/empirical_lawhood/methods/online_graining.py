# SPDX-License-Identifier: MPL-2.0
"""Bounded descriptions derived from the participant's ordinary delivered records."""

from collections import deque

from empirical_lawhood.methods.online_el import _key
from empirical_lawhood.methods.online_receivers import (
    MAX_BLIND_SECONDS,
    ReceiverAgenda,
    point,
    scope,
)

PROFILE = "participant-coarse-graining-v1"
BASELINE = "e9bc231b9820d80e46661c2bd1a6c97f4ac84b36"
PARENT_LIMIT = 128
HISTORY_LIMIT = 256
HISTORY_SECONDS = 2.20
ROW_LIMIT = 8
TIMED_FAMILY = 3
PARTNER_FAMILY = 4

INSTRUMENT = {
    "identity": PROFILE,
    "reference_revision": BASELINE,
    "construction_contacts": PARENT_LIMIT,
    "numerical_fit_contacts": 128,
    "parent_admission": "numerical or single held parameter contact, positive bound receipt and fresh same-scope endpoints",
    "numerical_questions": [16, 16],
    "maximum_renewals_per_origin": 1,
    "renewal_source_seconds": "6",
    "timed_history_observations": HISTORY_LIMIT,
    "timed_history_seconds": "2.20",
    "maximum_blind_seconds": "0.20",
    "nomination_lag_range_seconds": ["0.25", "2"],
    "scene_tracks_per_collection": ROW_LIMIT,
    "description_order": "timed selected receiver, then first differing present coordinate in declared channel order",
    "discrepancy": "same receiver start, scoped controls and doses, horizons within 0.010 s, endpoints differ by over 0.01 frozen receiver scales",
    "comparison": "pre-issue alternative on factual action, receipt-conditioned at common receiver, horizon and scale",
    "comparison_order": "earliest retained refinement of the issued question in the same scope and record condition, then family and question identity",
    "relative_position_columns": [1, 2, 3],
    "relative_position_body_channels": ["s0", "s1", "s2"],
    "range": "nearest bracketing positive same-input post-terminal windows, veto comparable observed absence",
    "entry_channels": "adapter-declared continuous or wrapped coordinates; discrete predicates retain exact equality",
    "scene": "declared received position minus co-delivered body position; scope, key tenure and frontier bind each ordinate",
}


class TimedHistory:
    def __init__(self, saved=()):
        if len(saved) > HISTORY_LIMIT:
            raise ValueError("timed history exceeds the instrument capacity")
        self.rows = deque(saved, maxlen=HISTORY_LIMIT)

    def append(self, observation):
        now = float(observation["source_time"])
        if self.rows:
            last = self.rows[-1]
            if (
                scope(last) != scope(observation)
                or not 0 <= now - float(last["source_time"]) <= MAX_BLIND_SECONDS
            ):
                self.rows.clear()
        while self.rows and now - float(self.rows[0]["source_time"]) > HISTORY_SECONDS:
            self.rows.popleft()
        self.rows.append({**point(observation), "values": observation["values"]})

    def witness(self, current, lag):
        """Certify the latest causal observation at/before the target and the following frontier."""
        if (
            current is None
            or lag is None
            or not self.rows
            or scope(current) != scope(self.rows[-1])
        ):
            return None
        now = float(current["source_time"])
        target = now - float(lag)
        following = None
        for obs in reversed(self.rows):
            if obs["sequence"] > current["sequence"]:
                continue
            source_time = float(obs["source_time"])
            if source_time <= target:
                if following is None or target - source_time > MAX_BLIND_SECONDS:
                    return None
                return {
                    "observation": obs,
                    "following": point(following),
                    "target_seconds": str(lag),
                    "actual_seconds": repr(now - source_time),
                }
            following = obs
        return None


def previous_at(sample, lag):
    w = sample.get("timed_witness")
    if not w or lag is None:
        return None
    target = float(sample["start"]["source_time"]) - float(lag)
    before = w["observation"]
    if (
        float(before["source_time"]) <= target < float(w["following"]["source_time"])
        and target - float(before["source_time"]) <= MAX_BLIND_SECONDS
    ):
        return before
    return None


class SituatedAgenda(ReceiverAgenda):
    def __init__(self, saved=None):
        super().__init__(saved)
        self.tracks = (saved or {}).get("scene_tracks", {})
        self.cursors = (saved or {}).get("scene_cursors", {})
        if len(self.tracks) > 16 or any(
            len(rows) > ROW_LIMIT for rows in self.tracks.values()
        ):
            raise ValueError("received scene exceeds the attention budget")
        self.relative_sources = self._sources()

    def _sources(self):
        result = {}
        for collection in sorted(self.tracks):
            for key, row in sorted(self.tracks[collection].items()):
                for axis, pair in enumerate(row["axes"]):
                    result[f"{collection}.{key}.{row['birth']}.{axis}"] = pair
        return result

    def state(self):
        return {
            **super().state(),
            "scene_tracks": self.tracks,
            "scene_cursors": self.cursors,
        }

    def interrupt(self, record, reason):
        super().interrupt(record, reason)
        self.tracks.clear()
        self.cursors.clear()
        self.relative_sources.clear()

    def rotation_victim(self, collection, tracked):
        return min(tracked, key=lambda k: (tracked[k]["birth"], k))

    def frame(self, current, previous, records):
        frame = super().frame(current, previous, records)
        now = float(current["source_time"])
        for rec in records:
            relation = rec.get("position_relation")
            if relation is None:
                continue
            collection = rec["id"]
            state = self.collections[collection]
            tracked = self.tracks.setdefault(collection, {})
            latest = state["point"]
            if state["members"] is None or rec.get("frontier") is None:
                tracked.clear()
                continue
            if latest["sequence"] != current["sequence"]:
                continue
            body = [
                current["values"][current["channel_ids"].index(k)]
                for k in relation["body_channels"]
            ]
            if None in body:
                tracked.clear()
                continue
            rows = {str(row[rec["membership_key"]]): row for row in rec["value"]}
            for key in list(tracked):
                old = tracked[key]["axes"][0][3]
                if (
                    key not in rows
                    or rec["frontier"] <= old["frontier"]
                    or now - float(old["source_time"]) > MAX_BLIND_SECONDS
                ):
                    del tracked[key]
            keys = sorted(rows, key=int)
            if not keys:
                continue
            cursor = self.cursors.get(collection, 0)
            # A full roster gives one new slot a turn after the old slot had several fresh updates.
            if (
                len(tracked) == ROW_LIMIT
                and len(rows) > ROW_LIMIT
                and cursor % ROW_LIMIT == 0
            ):
                del tracked[self.rotation_victim(collection, tracked)]
            for i in range(len(keys)):
                if len(tracked) == ROW_LIMIT:
                    break
                key = keys[(cursor + i) % len(keys)]
                tracked.setdefault(key, {"birth": current["sequence"], "axes": []})
            self.cursors[collection] = cursor + 1
            for key, track in tracked.items():
                witness = {
                    **latest,
                    "row_key": int(key),
                    "own_position_sequence": current["sequence"],
                }
                axes = []
                for axis, column in enumerate(relation["columns"]):
                    relative = repr(float(rows[key][column]) - float(body[axis]))
                    old = track["axes"][axis] if track["axes"] else None
                    pair = [
                        old[1] if old else None,
                        relative,
                        old[3] if old else None,
                        witness,
                    ]
                    name = f"{collection}.{key}.{track['birth']}.{axis}"
                    frame[name] = pair
                    axes.append(pair)
                track["axes"] = axes
        if records:
            sources = self._sources()
            for obsolete in self.relative_sources.keys() - sources.keys():
                self.ranges.pop(obsolete, None)
            self.relative_sources = sources
        return frame

    def offer_horizon(self, receiver, origin, horizon, current, record):
        super().offer(receiver, origin, horizon, current, record)

    def offer(self, receiver, origin, horizon, current, record):
        # A repeat on a distinct ordinary frontier can nominate its measured recurrence interval.
        key = "receiver." + _key([scope(current), receiver, horizon])
        previous = self.questions.get(key) or self.waiting.get(key)
        earlier = previous["latest_occurrence"][-1] if previous else None
        self.offer_horizon(receiver, origin, horizon, current, record)
        if earlier and earlier["sequence"] < origin[-1]["sequence"]:
            interval = float(origin[-1]["source_time"]) - float(earlier["source_time"])
            if float(horizon) < interval <= 2.0:
                self.offer_horizon(
                    receiver, [earlier, *origin], repr(interval), current, record
                )
