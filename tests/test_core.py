from datetime import datetime, timedelta, timezone

import pytest

from scrawl.cron import _format_days, _parse_schedule
from scrawl.db import search_pages
from scrawl.rag import build_context
from scrawl.changes import category_from_path, needs_sync, parse_drive_time


# --- sync: change detection -------------------------------------------------

MODIFIED = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


def test_parse_drive_time_is_aware_utc():
    parsed = parse_drive_time("2026-05-01T12:00:00.000Z")
    assert parsed == MODIFIED and parsed.tzinfo == timezone.utc


@pytest.mark.parametrize(
    "last_synced, expected",
    [
        (None, True),                                   # never synced
        (MODIFIED - timedelta(minutes=1), True),        # edited after last sync
        (MODIFIED, False),                              # synced exactly at edit time
        (MODIFIED + timedelta(hours=1), False),         # synced after edit
    ],
)
def test_needs_sync(last_synced, expected):
    assert needs_sync(last_synced, MODIFIED) is expected


def test_force_always_syncs():
    assert needs_sync(MODIFIED + timedelta(days=1), MODIFIED, force=True)


def test_aware_db_timestamps_are_converted_not_relabeled():
    # 07:30 in UTC-05:00 is 12:30 UTC, after the 12:00 edit, so nothing to sync.
    # Relabeling the timezone (the old behavior) would read it as 07:30 UTC and resync.
    central = timezone(timedelta(hours=-5))
    assert needs_sync(datetime(2026, 5, 1, 7, 30, tzinfo=central), MODIFIED) is False


def test_naive_db_timestamps_are_treated_as_utc():
    assert needs_sync(datetime(2026, 5, 1, 11, 0), MODIFIED) is True
    assert needs_sync(datetime(2026, 5, 1, 13, 0), MODIFIED) is False


@pytest.mark.parametrize(
    "path, category",
    [("Work/Meetings/Q3", "Work"), ("Personal", "Personal"), ("", "")],
)
def test_category_from_path(path, category):
    assert category_from_path(path) == category


# --- search: query building -------------------------------------------------

class RecordingConn:
    def __init__(self, rows=()):
        self.rows = list(rows)
        self.sql = self.params = None

    def execute(self, sql, params):
        self.sql, self.params = sql, params
        return self

    def fetchall(self):
        return self.rows


def test_search_without_filters_has_no_where_clause():
    conn = RecordingConn([("text", 2, "Journal", "Personal", "Personal", 0.1)])
    results = search_pages(conn, [0.1, 0.2], top_k=3)
    assert "WHERE" not in conn.sql
    assert conn.params == ["[0.1, 0.2]", 3]
    assert results == [
        {"transcription": "text", "page_number": 2, "notebook_name": "Journal",
         "folder_path": "Personal", "category": "Personal", "distance": 0.1}
    ]


def test_search_filters_are_parameterized_in_order():
    conn = RecordingConn()
    search_pages(conn, [0.5], top_k=5, category="Work", folder_path="Work/Meetings", tag="q3")
    assert conn.sql.count("%s") == len(conn.params)
    assert conn.params == ["[0.5]", "Work", "Work/Meetings%", "q3", 5]
    assert "q3" not in conn.sql and "Work" not in conn.sql  # values never interpolated


# --- rag: context assembly --------------------------------------------------

def test_build_context_labels_each_page_for_citation():
    context = build_context([
        {"notebook_name": "Journal", "folder_path": "Personal", "page_number": 4, "transcription": "Dentist Tue"},
        {"notebook_name": "Ideas", "folder_path": "", "page_number": 1, "transcription": "Scrawl v2"},
    ])
    assert "--- Journal [Personal], Page 4 ---\nDentist Tue" in context
    assert "--- Ideas, Page 1 ---\nScrawl v2" in context


# --- cron: schedule display -------------------------------------------------

@pytest.mark.parametrize(
    "field, label",
    [
        ("*", "Every day"),
        ("1-5", "Mon-Fri"),
        ("1,5", "Mon, Fri"),          # a two-day list is not a range
        ("1,3,5", "Mon, Wed, Fri"),
        ("0", "Sun"),
    ],
)
def test_format_days(field, label):
    assert _format_days(field) == label


def test_parse_schedule():
    line = "30 7 * * 1-5 cd /srv/scrawl && uv run python scripts/cron_sync.py # scrawl-sync"
    assert _parse_schedule(line) == {
        "minute": "30", "hour": "7", "day_of_month": "*", "month": "*",
        "day_of_week": "1-5", "enabled": True,
    }
    assert _parse_schedule("bad line") is None
