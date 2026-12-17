# SPDX-License-Identifier: MPL-2.0
"""Immutable, scoped external approvals for a specified experiment. No signing keys."""

from hashlib import sha256
import json
import os
from pathlib import Path
import time
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def canonical(value):
    return json.dumps(
        value, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode()


def identity(value):
    return sha256(canonical(value)).hexdigest()


def require_signatures(document, keys, roles, scope, *, now=None):
    """Pin keys in the authority service, outside the supplied experiment."""
    if set(document) != {"permit", "signatures"} or set(document["signatures"]) != set(
        roles
    ):
        raise PermissionError("wrong signer census")
    message = document["permit"]
    if (
        set(message) != {"scope", "start", "until", "binding"}
        or message["scope"] != scope
    ):
        raise PermissionError("wrong access scope")
    clock = time.time() if now is None else now
    if not (
        type(message["start"]) is int
        and type(message["until"]) is int
        and message["start"] <= clock < message["until"]
    ):
        raise PermissionError("permission not current")
    try:
        material = [bytes.fromhex(keys[k]) for k in roles]
        if len(set(material)) != len(roles):
            raise PermissionError("independent role keys required")
        for role, raw in zip(roles, material, strict=True):
            Ed25519PublicKey.from_public_bytes(raw).verify(
                bytes.fromhex(document["signatures"][role]), canonical(message)
            )
    except (KeyError, ValueError, InvalidSignature, TypeError) as e:
        raise PermissionError("invalid signature or unknown signer") from e
    return message["binding"]


def persist(path, record):
    """Exclusive, replay-safe receipt. Never overwrite a contacted assignment."""
    path = Path(path)
    data = canonical(record) + b"\n"
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return sha256(data).hexdigest()
