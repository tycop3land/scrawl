"""Change detection for Drive notebooks. Pure functions, no I/O."""

from datetime import datetime, timezone


def parse_drive_time(value: str) -> datetime:
    """Parse Drive's RFC 3339 `modifiedTime` (e.g. 2026-05-01T12:00:00.000Z) as an aware UTC datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def category_from_path(folder_path: str) -> str:
    """The top-level Drive folder is the notebook's category."""
    return folder_path.split("/")[0] if folder_path else ""


def needs_sync(last_synced_at: datetime | None, modified_at: datetime, force: bool = False) -> bool:
    """True if a notebook changed in Drive since it was last synced (or a resync is forced).

    Timestamps are compared as instants: an aware DB timestamp is converted to UTC,
    never relabeled, and a naive one is assumed to be UTC.
    """
    if force or last_synced_at is None:
        return True
    if last_synced_at.tzinfo is None:
        last_synced_at = last_synced_at.replace(tzinfo=timezone.utc)
    return last_synced_at.astimezone(timezone.utc) < modified_at.astimezone(timezone.utc)
