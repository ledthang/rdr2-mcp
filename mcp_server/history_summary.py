"""Summarize exactly two caller-selected, already stored historical samples."""
import sqlite3

from session_summary import summarize


_MAX_ID = 2**53 - 1


def compare_selected_history(store, before_id, after_id, *, warnings=False, confirm=False):
    if confirm is not True:
        return {"state": "confirmation_required", "historical": True}
    if (type(before_id) is not int or type(after_id) is not int
            or not 1 <= before_id < after_id <= _MAX_ID):
        return {"state": "invalid_selection", "historical": True}
    try:
        before = store.replay(before_id)
        after = store.replay(after_id)
        report = summarize(before, after, include_warnings=warnings is True)
    except (OSError, ValueError, sqlite3.Error, RecursionError, OverflowError):
        # Paths, raw snapshot data, and SQLite details never leave the operator's host.
        return {"state": "history_unavailable", "historical": True,
                "note": "Select retained telemetry records in order from the same game instance."}
    return {"state": "historical_summary", "snapshot_ids": [before_id, after_id], **report}
