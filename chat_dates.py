"""
Derive approximate chat creation time from ChatGPT conversation IDs.

ChatGPT conversation UUIDs encode a Unix timestamp in the first 32 bits
(first 8 hex characters, no dashes). This gives us an approximate "chat started at"
when no official export with create_time is available.
"""
from datetime import datetime
from typing import Optional

# Plausible range: 2020-01-01 to 2035 (Unix sec)
MIN_TS = 1577836800   # 2020-01-01
MAX_TS = 2049859200   # 2035-01-01


def created_at_from_chat_id(chat_id: str) -> Optional[str]:
    """
    Return ISO8601 datetime string if chat_id embeds a plausible Unix timestamp
    in its first 8 hex chars; otherwise None.
    """
    if not chat_id or len(chat_id) < 8:
        return None
    hex8 = chat_id.replace("-", "")[:8]
    try:
        ts = int(hex8, 16)
    except ValueError:
        return None
    if not (MIN_TS <= ts <= MAX_TS):
        return None
    dt = datetime.utcfromtimestamp(ts)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def created_at_datetime_from_chat_id(chat_id: str) -> Optional[datetime]:
    """Same as created_at_from_chat_id but returns a datetime (UTC)."""
    s = created_at_from_chat_id(chat_id)
    if s is None:
        return None
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")
