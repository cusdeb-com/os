#!/usr/bin/python3
"""Encode bridge commands and decode helper replies on the ASCII stdio channel.

Helpers for tray IDs, update coalescing and recovery are independent of GTK
and D-Bus so they can be used without a running desktop session.
"""

from math import ceil

HELPER_RETRY_LIMIT = 5
HELPER_RETRY_WINDOW = 60
MAX_TRAY_ID = 65535
MAX_SET_LINE_BYTES = 16 * 1024
MAX_TOOLTIP_UTF16_UNITS = 127
# A 40x40 ICO and the longest tooltip fit in a single hex-encoded SET line.
MAX_ICON_SIDE = 40
PROTOCOL_VERSION = 2


def recoverable_service_names(preferred, unique, owners):
    """Prefer known SNI service names and include owners that have no such name."""
    preferred = list(preferred)
    named_owners = {owners[name] for name in preferred if name in owners}
    selected = preferred.copy()
    seen_owners = set()
    for name in unique:
        owner = owners.get(name)
        if owner is not None and owner not in named_owners and owner not in seen_owners:
            selected.append(name)
            seen_owners.add(owner)
    return selected


def registered_item_key(owner, path):
    """Identify an SNI object by its D-Bus owner and object path."""
    return owner, path


def helper_retry_delay(attempts, now):
    """Back off helper starts, limiting them to five attempts per window."""
    recent = [stamp for stamp in attempts if now - stamp < HELPER_RETRY_WINDOW]
    if len(recent) >= HELPER_RETRY_LIMIT:
        return ceil(HELPER_RETRY_WINDOW - (now - recent[0]))
    return min(2 ** max(0, len(recent) - 1), 30)


class TrayIdAllocator:
    """Allocate tray IDs round-robin while skipping IDs currently in use."""

    def __init__(self, first=1):
        """Set the first candidate tray ID within the protocol range."""
        if not 1 <= first <= MAX_TRAY_ID:
            raise ValueError("first tray ID must be between 1 and 65535")
        self.next_id = first

    def allocate(self, occupied):
        """Return the next unused ID, or None if all IDs are occupied."""
        occupied = set(occupied)
        for _ in range(MAX_TRAY_ID):
            candidate = self.next_id
            self.next_id = 1 if candidate == MAX_TRAY_ID else candidate + 1
            if candidate not in occupied:
                return candidate
        return None


class UpdateCoalescer:
    """Keep the latest update per key and emit at most once per interval."""

    def __init__(self, interval=0.1):
        """Initialize an empty queue with a positive interval in seconds."""
        if interval <= 0:
            raise ValueError("interval must be positive")
        self.interval = interval
        self.pending = {}

    def schedule(self, key, value, now):
        """Replace a pending value while keeping its original deadline."""
        if key in self.pending:
            deadline, _ = self.pending[key]
            self.pending[key] = (deadline, value)
        else:
            self.pending[key] = (now + self.interval, value)

    def pop_due(self, now):
        """Return and remove updates whose deadlines have passed."""
        due = [key for key, (deadline, _) in self.pending.items() if deadline <= now]
        return [(key, self.pending.pop(key)[1]) for key in due]

    def next_delay(self, now):
        """Return seconds until the next deadline, or None for an empty queue."""
        if not self.pending:
            return None
        return max(0.0, min(deadline for deadline, _ in self.pending.values()) - now)


def _tooltip_hex(tooltip):
    """Encode UTF-8 text that fits the helper's UTF-16 tooltip buffer."""
    if not isinstance(tooltip, str):
        raise TypeError("tooltip must be text")
    chars = []
    units = 0
    for char in tooltip:
        if char == "\x00":
            break
        char_units = 2 if ord(char) > 0xFFFF else 1
        if units + char_units > MAX_TOOLTIP_UTF16_UNITS:
            break
        chars.append(char)
        units += char_units
    return "".join(chars).encode("utf-8").hex() or "-"


def format_set_message(tray_id, icon, tooltip):
    """Encode ICO bytes and a tooltip as a bounded ASCII SET line."""
    if not isinstance(tray_id, int) or not 1 <= tray_id <= MAX_TRAY_ID:
        raise ValueError("tray ID must be between 1 and 65535")
    icon = bytes(icon)
    if not icon:
        raise ValueError("icon data must not be empty")
    line = f"SET {tray_id} {icon.hex()} {_tooltip_hex(tooltip)}\n".encode("ascii")
    if len(line) > MAX_SET_LINE_BYTES:
        raise ValueError("SET message exceeds the 16 KiB protocol limit")
    return line


def parse_helper_message(line):
    """Return a typed tuple for a HELLO, RESULT or EVENT line."""
    if isinstance(line, (bytes, bytearray)):
        line = line.decode("ascii")
    if not isinstance(line, str) or "\n" in line.rstrip("\r\n"):
        raise ValueError("expected exactly one protocol line")
    fields = line.strip().split()
    if len(fields) == 4 and fields[0] == "HELLO":
        version, width, height = map(int, fields[1:])
        if width < 1 or height < 1:
            raise ValueError("HELLO icon dimensions must be positive")
        return ("HELLO", version, min(width, MAX_ICON_SIDE), min(height, MAX_ICON_SIDE))
    if len(fields) == 4 and fields[0] == "RESULT":
        operation, tray_id, result = fields[1:]
        tray_id = int(tray_id)
        if operation not in ("SET", "DELETE") or not 1 <= tray_id <= MAX_TRAY_ID:
            raise ValueError("invalid RESULT operation or tray ID")
        if result not in ("0", "1"):
            raise ValueError("RESULT status must be 0 or 1")
        return ("RESULT", operation, tray_id, result == "1")
    if len(fields) == 5 and fields[0] == "EVENT":
        tray_id, action, x, y = fields[1:]
        tray_id = int(tray_id)
        x, y = int(x), int(y)
        if not 1 <= tray_id <= MAX_TRAY_ID or action not in ("CONTEXT", "ACTIVATE"):
            raise ValueError("invalid EVENT action or tray ID")
        if not -(2**31) <= x < 2**31 or not -(2**31) <= y < 2**31:
            raise ValueError("EVENT coordinates are outside signed 32-bit range")
        return ("EVENT", tray_id, action, x, y)
    raise ValueError("unrecognized tray helper message")
