# SPDX-License-Identifier: MPL-2.0
"""Ordinary QuakeWorld participant effects; no task or policy is implied."""
from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

PROTOCOL = "el.quake.client.v1"
MAX_MESSAGE_BYTES = 262144
ORDINARY_COMMANDS = frozenset(('+scores', '+wp_stats', '-scores', '-wp_stats', 'about', 'agree', 'break', 'commands', 'effi', 'handicap', 'kill', 'killer', 'lastscores', 'lastscoresktx', 'laststats', 'mapcycle', 'maps', 'motd', 'newcomer', 'next_map', 'no', 'pause', 'ready', 'rules', 'say', 'say_team', 'scores', 'slowready', 'stats', 'status1', 'status2', 'time', 'toggleready', 'tpmsg', 'victim', 'votemap', 'whoskin', 'whovote', 'yes'))


def _integer(value: object, low: int, high: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{field} must be an integer in [{low}, {high}]")
    return value


def validate_request(request: Mapping[str, Any]) -> dict[str, Any]:
    """Validate requested values without silently replacing them by encodings."""
    value = dict(request)
    required = {"request_id", "request_sequence", "bridge_instance", "world_instance", "connection_generation", "body_generation", "world_generation", "expires_server_time", "expires_client_time", "duration_ms", "angles", "forwardmove", "sidemove", "upmove", "buttons", "impulse"}
    if set(value) - required - {"ordinary_command"} or required - set(value):
        raise ValueError("request fields do not match the declared ordinary effect schema")
    for field in ("request_id", "bridge_instance", "world_instance"):
        if not isinstance(value[field], str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", value[field]):
            raise ValueError(f"invalid {field}")
    for field in ("request_sequence", "connection_generation", "body_generation", "world_generation"):
        _integer(value[field], 1, 2**31 - 1, field)
    _integer(value["duration_ms"], 0, 250, "duration_ms")
    _integer(value["buttons"], 0, 15, "buttons")
    _integer(value["impulse"], 0, 255, "impulse")
    for field in ("forwardmove", "sidemove", "upmove"):
        _integer(value[field], -508, 508, field)
    for field in ("expires_server_time", "expires_client_time"):
        if isinstance(value[field], bool) or not isinstance(value[field], (float, int)) or not math.isfinite(value[field]) or value[field] < 0:
            raise ValueError(f"invalid {field}")
    angles = value["angles"]
    if not isinstance(angles, (list, tuple)) or len(angles) != 3 or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or abs(x) > 360000 for x in angles):
        raise ValueError("angles must contain three finite degree values")
    value["angles"] = list(angles)
    command = value.get("ordinary_command", "")
    if not isinstance(command, str) or len(command.encode("utf-8")) > 256 or any(ord(c) < 32 or c in ';"\\' for c in command):
        raise ValueError("ordinary command contains unsupported control syntax")
    if command and (not command.split() or command.split()[0] not in ORDINARY_COMMANDS):
        raise ValueError("command is not part of this installation's ordinary command census")
    if command and value["duration_ms"]:
        raise ValueError("ordinary command and held primitive request have distinct finite contacts")
    if not value["duration_ms"] and not command:
        raise ValueError("a primitive request requires a positive duration")
    return value
