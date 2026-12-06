# SPDX-License-Identifier: MPL-2.0
"""Declared ordinary-client measurements for an exploratory organisation.

Only this adapter assigns native meanings to coordinates. Missing values remain
missing. Original native records, packet bytes and timing remain separate custody.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from typing import Any


from empirical_lawhood.domains.quake.native_contracts import ORDINARY_COMMANDS


@dataclass(frozen=True)
class SensoryCoordinate:
    channel_id: str
    path: tuple[str | int, ...]
    native_origin: str
    units: str
    temporal_origin: str


_PREDICTION = "client prediction represented_client_prediction_time; not an authoritative server position"
_CACHE = "latest ordinary delivered client stat cache; individual stat-update time is unavailable"
SENSORY_COORDINATES = (
    *(SensoryCoordinate(f"s{i}", ("position", i), f"ezQuake cl.simorg[{i}]", "quake_units", _PREDICTION) for i in range(3)),
    *(SensoryCoordinate(f"s{i + 3}", ("velocity", i), f"ezQuake cl.simvel[{i}]", "quake_units_per_second", _PREDICTION) for i in range(3)),
    *(SensoryCoordinate(f"s{i + 6}", ("view_angles", i), f"ezQuake cl.simangles[{i}]", "degrees", _PREDICTION) for i in range(3)),
    SensoryCoordinate("s9", ("health",), "ezQuake cl.stats[STAT_HEALTH]", "native_integer", _CACHE),
    SensoryCoordinate("s10", ("armor",), "ezQuake cl.stats[STAT_ARMOR]", "native_integer", _CACHE),
    SensoryCoordinate("s11", ("ammo",), "ezQuake cl.stats[STAT_AMMO]", "native_integer", _CACHE),
    *(SensoryCoordinate(f"s{i + 12}", ("ordinary_stats", key), f"ezQuake cl.stats[{symbol}]", "native_integer", _CACHE)
      for i, (key, symbol) in enumerate((
          ("active_weapon", "STAT_ACTIVEWEAPON"), ("inventory_bits", "STAT_ITEMS"),
          ("shells", "STAT_SHELLS"), ("nails", "STAT_NAILS"), ("rockets", "STAT_ROCKETS"),
          ("cells", "STAT_CELLS"), ("weapon_model", "STAT_WEAPON")))),
    SensoryCoordinate("s19", ("ordinary_stats", "weapon_frame"),
        "ezQuake cl.frames[cl.validsequence & UPDATE_MASK].playerstate[cl.playernum].weaponframe",
        "native_integer", "latest ordinary delivered own-player animation state; individual update time is unavailable"),
)
SENSORY_CHANNEL_IDS = tuple(coordinate.channel_id for coordinate in SENSORY_COORDINATES)
SENSORY_CHANNEL_KINDS = tuple(
    {"kind": "periodic", "period": 360} if 6 <= index <= 8 else
    {"kind": "bitset"} if index == 13 else
    {"kind": "categorical"} if index in (12, 18, 19) else {"kind": "numeric"}
    for index in range(len(SENSORY_COORDINATES))
)
MAX_ORDINARY_RECORD_BYTES = 196608
ACTION_DURATION_MS = 64
MOVEMENT_GAIN = 508
VIEW_INCREMENT_DEGREES = 15


def _numeric_at(message: Mapping[str, Any], path: tuple[str | int, ...]) -> float | None:
    value: Any = message
    try:
        for component in path:
            if isinstance(component, str) and not isinstance(value, Mapping):
                return None
            if isinstance(component, int) and not isinstance(value, (list, tuple)):
                return None
            value = value[component]
    except (KeyError, IndexError):
        return None
    if type(value) not in (int, float):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) else None


def sensory_vector(message: Mapping[str, Any]) -> tuple[float | None, ...] | None:
    """Return anonymous ordinary sensory values; metadata never becomes a value.

    Receipt counts, request IDs, lifecycle generations and wall clocks cannot
    leak into the learner's sensory vector. Raw packets are retained as ordinary
    inputs through a distinct typed record port. They are not scalar targets.
    """
    if message.get("type") != "observation" or message.get("channel") != "client_state":
        return None
    return tuple(_numeric_at(message, coordinate.path) for coordinate in SENSORY_COORDINATES)


def sensory_provenance() -> dict[str, Any]:
    """Operator-visible inheritance declaration, outside the anonymous learner."""
    return {
        "schema": "el.quake.sensory-interface.v4",
        "representation": "typed own-state measurements, ordinary packet bytes, and client-received scene records",
        "missing": "None means unavailable; no interpolation, zero fill or server-state query",
        "coordinates": [{"channel_id": item.channel_id, "native_path": list(item.path),
            "native_origin": item.native_origin, "units": item.units,
            "temporal_origin": item.temporal_origin, **SENSORY_CHANNEL_KINDS[index]}
            for index, item in enumerate(SENSORY_COORDINATES)],
        "ordinary_records": {
            "r0": "Exact ordinary packet bytes as hexadecimal; no numerical metric or supplied decoder",
            "r1": "Current ordinarily received player states; opaque rows, no opponent or task labels",
            "r2": "Current ordinarily received entity states; opaque rows, no server query or map lookup",
            "availability": "Scene records update only at a new delivered packet frontier; unavailable projections are explicit null",
            "membership": "Column zero identifies a received player slot or entity number at its declared packet frontier within this body and clock.",
            "record_scope": "Each record carries the clock and body derived from its own native envelope. Missing identity stays unavailable.",
            "value_byte_bound": MAX_ORDINARY_RECORD_BYTES,
            "scope": "Client-receivable data, not human-identical pixels/audio or omniscient world state",
        },
        "excluded": ["server geometry", "route files", "other-player hidden state", "game objectives", "rewards",
            "observer and broadcast input"],
        "excluded_from_numeric_coordinates": ["request identity", "native lifecycle identifiers", "clock values"],
        "packet_metadata": "Exact ordinary bytes include the declared own-context and receipt extension; these are not hidden from the record port",
    }


def _record_scope(message):
    identity = [message.get(key) for key in ("bridge_instance", "world_instance", "world_generation", "connection_generation")]
    if (any(not isinstance(value, str) or not value for value in identity[:2])
            or any(type(value) is not int or value <= 0 for value in identity[2:])):
        return {"clock_id": None, "context_id": None}
    clock_token = sha256(json.dumps(identity, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    context = identity + [message.get("body_generation")]
    if type(context[-1]) is not int or context[-1] <= 0:
        return {"clock_id": "ordinary-client-prediction." + clock_token, "context_id": None}
    context_token = sha256(json.dumps(context, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return {"clock_id": "ordinary-client-prediction." + clock_token, "context_id": "native-body." + context_token}


def sensory(message: Mapping[str, Any]) -> dict[str, Any] | None:
    """Adapt native values and separate coordinates into the generic input port."""
    values = sensory_vector(message)
    source_time = _numeric_at(message, ("represented_client_prediction_time",))
    scope = _record_scope(message)
    if values is None or source_time is None or scope["context_id"] is None:
        return None
    return {"values": list(values), "channel_ids": list(SENSORY_CHANNEL_IDS),
        "channel_kinds": [dict(item) for item in SENSORY_CHANNEL_KINDS], "source_time": source_time, **scope}


def situated_sensory(message):
    result = sensory(message)
    if result:
        result['continuous_entries'] = {f's{i}': (360 if i >= 6 else None) for i in range(9)}
    return result


def situated_records(message):
    records = ordinary_records(message)
    for record in records:
        if record['kind'] == 'collection':
            record['position_relation'] = {'columns': [1, 2, 3], 'body_channels': ['s0', 's1', 's2']}
    return records


def ordinary_records(message: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Deliver actual ordinary records without turning category codes into geometry.

    A null value revokes availability. Absence means this event has no update.
    Original native bytes remain primary custody, including any representation loss.
    """
    if message.get("type") != "observation":
        return []
    selected = []
    if message.get("channel") == "ordinary_server_packet":
        value = message.get("packet_hex")
        if not isinstance(value, str) or len(value) > 131070 or len(value) % 2:
            value = None
        else:
            try:
                bytes.fromhex(value)
            except ValueError:
                value = None
        selected.append(("r0", "bytes", value))
    elif message.get("channel") == "client_state" and isinstance(message.get("ordinary_scene"), Mapping):
        scene = message["ordinary_scene"]
        for identity, key in (("r1", "players"), ("r2", "entities")):
            value = scene.get(key)
            if (scene.get(key + "_complete") is not True or not isinstance(value, list)
                    or any(not isinstance(row, list) or len(row) != 11
                           or any(not _finite_scene_value(item) for item in row)
                           for row in value)):
                value = None
            selected.append((identity, "collection", value))
    records = []
    scope = _record_scope(message)
    for identity, kind, value in selected:
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if len(encoded) > MAX_ORDINARY_RECORD_BYTES:
            value, encoded = None, b"null"
        structure = {}
        if kind == "collection":
            structure = {"membership_key": 0, "frontier": scene.get("player_packet" if identity == "r1" else "entity_packet")}
        records.append({"id": identity, "kind": kind, "value": value, "scope": scope, **structure,
                        "payload_sha256": sha256(encoded).hexdigest(), "available": value is not None})
    return records


def _finite_scene_value(value: Any) -> bool:
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def control_menu() -> list[dict[str, Any]]:
    """Expose every selected primitive through opaque finite actuator values."""
    return ([{"id": f"a{i}", "values": [-1, 0, 1]} for i in range(6)]
        + [{"id": f"a{i}", "values": [0, 1]} for i in range(6, 10)]
        + [{"id": "a10", "values": list(range(256)), "kind": "categorical"}])


def _control_value(value: Any, allowed: list[int]) -> int:
    if type(value) not in (str, int, float):
        raise ValueError("actuator value must be an exact finite declared number")
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("invalid actuator value") from exc
    if not number.is_finite() or number not in allowed:
        raise ValueError("actuator value is outside its declared alternatives")
    return int(number)


COMMAND_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789 "

_COMMAND_NAMES = tuple(sorted(ORDINARY_COMMANDS))
_LITERAL_COMMANDS = {"say", "say_team", "tpmsg", "handicap", "votemap"}


def contact_profile():
    """Opaque capabilities offered to the participant at its first decision."""
    return {"held_ms": [1, 250], "continuous": [f"a{i}" for i in range(6)],
            "commands": [{"id": f"c{i}", "argument": "literal" if name in _LITERAL_COMMANDS else "none"}
                         for i, name in enumerate(_COMMAND_NAMES)],
            "alphabet": COMMAND_ALPHABET, "maximum_literal": 32}


def _fraction(value):
    if type(value) not in (int, float, str):
        raise ValueError("finite actuator fraction required")
    try:
        n = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("invalid actuator fraction") from exc
    if not n.is_finite() or abs(n) > 1:
        raise ValueError("actuator fraction exceeds installed range")
    return n


def _ordinary_command(selected):
    if not isinstance(selected, dict) or set(selected) != {"id", "argument"}:
        raise ValueError("ordinary command requires an opaque selection and a literal")
    for i, name in enumerate(_COMMAND_NAMES):
        if selected["id"] == f"c{i}":
            arg = selected["argument"]
            if (not isinstance(arg, str) or len(arg) > 32 or any(c not in COMMAND_ALPHABET for c in arg)
                    or (arg and name not in _LITERAL_COMMANDS)):
                raise ValueError("ordinary argument exceeds the declared literal interface")
            return name + (" " + arg if arg else "")
    raise ValueError("unknown ordinary command")


def native_operands(proposal: Mapping[str, Any], message: Mapping[str, Any]) -> dict[str, Any]:
    """Map one opaque selection to ordinary primitives, without choosing it.

    Identity, receipt ancestry, expiry and origin are supplied by the operational
    owner. Relative angles use native input state, distinct from predicted view.
    """
    selected = proposal.get("controls")
    expanded = (proposal.get("scientific") or {}).get("schema") in ("el.online-inquiry-proposal.v4", "el.online-inquiry-proposal.v5", "el.online-inquiry-proposal.v6", "el.online-inquiry-proposal.v7", "el.online-inquiry-proposal.v8", "el.online-inquiry-proposal.v9", "el.online-inquiry-proposal.v10", "el.online-inquiry-proposal.v11", "el.online-inquiry-proposal.v12")
    duration = proposal.get("duration_ms")
    cmd = proposal.get("command")
    if expanded and (type(duration) is not int or not (duration == 0 if cmd is not None else 1 <= duration <= 250)):
        raise ValueError("contact duration differs from the installed primitive or command profile")
    if not expanded and (cmd is not None or type(duration) is not int or duration != ACTION_DURATION_MS):
        raise ValueError("proposal must retain its declared 64 ms maximum duration")
    declarations = control_menu()
    if not isinstance(selected, Mapping) or set(selected) != {item["id"] for item in declarations}:
        raise ValueError("proposal must select all eleven declared primitive controls")
    values = {item["id"]: (_fraction(selected[item["id"]]) if expanded and i < 6
                           else _control_value(selected[item["id"]], item["values"])) for i, item in enumerate(declarations)}
    if cmd is not None and any(values.values()):
        raise ValueError("a command contact requires neutral held controls")
    if message.get("type") != "observation" or message.get("channel") != "client_state":
        raise ValueError("actuator mapping requires an ordinary client-state record")
    angles = [_numeric_at(message, ("input_view_angles", axis)) for axis in range(3)]
    if any(angle is None for angle in angles):
        raise ValueError("current native input view angles are unavailable")
    return {"duration_ms": duration, **({"ordinary_command": _ordinary_command(cmd)} if cmd is not None else {}),
        "angles": [angle + VIEW_INCREMENT_DEGREES * float(values[f"a{axis + 3}"]) for axis, angle in enumerate(angles)],
        "forwardmove": 4 * round(127 * values["a0"]), "sidemove": 4 * round(127 * values["a1"]),
        "upmove": 4 * round(127 * values["a2"]),
        "buttons": sum(values[f"a{bit + 6}"] << bit for bit in range(4)), "impulse": values["a10"]}


def control_provenance() -> dict[str, Any]:
    return {"schema": "el.quake.opaque-actuator-interface.v2", "default_duration_ms": ACTION_DURATION_MS,
        "profile": contact_profile(), "command_map": {f"c{i}": name for i, name in enumerate(_COMMAND_NAMES)},
        "encoding": "Movement rounds to the nearest multiple of four native units, ties to even. Relative view spans 15 degrees per axis before native angle encoding.",
        "coordinates": [{"id": f"a{i}", "native_operand": field, "gain": MOVEMENT_GAIN}
            for i, field in enumerate(("forwardmove", "sidemove", "upmove"))]
            + [{"id": f"a{i + 3}", "native_operand": f"angles[{i}]", "gain_degrees": VIEW_INCREMENT_DEGREES,
                "reference": f"ezQuake cl.viewangles[{i}], supplied as input_view_angles"} for i in range(3)]
            + [{"id": f"a{i + 6}", "native_operand": f"buttons bit {i}"} for i in range(4)]
            + [{"id": "a10", "native_operand": "impulse", "range": [0, 255]}],
        "scope": "Inherited actuator wiring and finite contact duration; no map, movement tactic, opponent or objective knowledge"}


def receipt_evidence(message: Mapping[str, Any]) -> dict[str, Any] | None:
    """Translate actual native receipt facts into a domain-neutral evidence port.

    The original complete native JSON stays in primary custody. This projection
    cannot equate positive movement duration with delivery of a lost discrete
    input. Unspecified or contradictory native delivery evidence stays false.
    """
    if message.get("type") != "receipt" or not isinstance(message.get("request_id"), str):
        return None
    requested = message.get("requested_ms")
    applied = message.get("server_applied_ms")
    requested_impulse = message.get("requested_impulse")
    received_impulse = message.get("server_received_impulse")
    confirmed = (message.get("control_values_received") is True
        and type(requested) is int and type(applied) is int and 0 < applied <= requested
        and type(requested_impulse) is int and type(received_impulse) is int
        and 0 <= requested_impulse <= 255 and requested_impulse == received_impulse)
    detail = {}
    if "ordinary_command_dispatched" in message:
        detail["command_dispatched"] = message["ordinary_command_dispatched"] is True
    for name in ("first_integration_server_time", "last_integration_server_time", "server_time", "request_world_instance"):
        if message.get(name) is not None:
            detail[name] = str(message[name])
    return {**detail, "request_id": message["request_id"], "request_sequence": message.get("request_sequence"),
        "status": str(message.get("status", "unknown")), "terminal": message.get("terminal") is True,
        "sequence": message.get("sequence"), "requested_duration_ms": requested,
        "applied_duration_ms": applied, "control_values_received": confirmed}
