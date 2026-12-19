"""The only thing that leaves the stop: a small signed message with numbers.

No image, box or position is included. The signature (HMAC-SHA256 with a secret
shared with the depot) lets the depot reject forged or altered messages. It does
not hide the contents; use an encrypted connection (TLS) when sending.
"""

import hashlib
import hmac
import json
import os
from datetime import timezone

KEY_ENV = "DEPOTBRAIN_KEY"
VERSION = 1
STATUSES = ("ok", "warming_up", "offline")


def build(stop_id, camera_id, when, status, count, confidence, at_least=False):
    if status not in STATUSES:
        raise ValueError(f"unknown status: {status}")
    return {
        "v": VERSION,
        "stop_id": stop_id,
        "camera_id": camera_id,
        "time": when.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "status": status,
        "count": count,
        "confidence": confidence,
        "at_least": at_least,
    }


def _signature(body, key):
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()


def sign(body, key):
    return {**body, "sig": _signature(body, key)}


def verify(message, key):
    body = {k: v for k, v in message.items() if k != "sig"}
    return hmac.compare_digest(str(message.get("sig", "")), _signature(body, key))


def key_from_environment():
    return os.environ.get(KEY_ENV) or None
