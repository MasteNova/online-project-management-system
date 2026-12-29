"""Shared utilities. UUIDv7 per Doc 02 §1.2."""
from __future__ import annotations

import secrets
import time
import uuid


def uuid7() -> uuid.UUID:
    """Time-ordered UUID (RFC 9562 v7).

    Layout: 48-bit unix-ms | 4-bit version | 12-bit rand_a | 2-bit variant | 62-bit rand_b.
    Millisecond ordering gives B-tree insert locality; randomness within a
    millisecond is acceptable (we do not rely on strict intra-ms ordering).
    """
    ts_ms = time.time_ns() // 1_000_000
    value = (ts_ms & 0xFFFFFFFFFFFF) << 80
    value |= 0x7 << 76
    value |= secrets.randbits(12) << 64
    value |= 0b10 << 62
    value |= secrets.randbits(62)
    return uuid.UUID(int=value)


ZERO_UUID = uuid.UUID(int=0)
