import os
from datetime import datetime

import pytest

from log_analyzer import (
    LogEntry,
    count_levels,
    errors_by_hour,
    parse_file,
    parse_line,
    parse_lines,
    top_error_messages,
)

SAMPLE_LOG = os.path.join(os.path.dirname(__file__), "..", "sample_logs", "server.log")


def entry(timestamp, level, message):
    return LogEntry(datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S"), level, message)


# ---------------------------------------------------------------- parsing

def test_parse_line_valid():
    result = parse_line("2026-12-08 13:59:01 ERROR Database connection timed out\n")
    assert result == entry("2026-12-08 13:59:01", "ERROR", "Database connection timed out")


def test_parse_line_keeps_message_with_spaces_and_symbols():
    result = parse_line("2026-12-08 08:22:05 WARNING Slow response from /api/orders (1250 ms)")
    assert result.message == "Slow response from /api/orders (1250 ms)"


@pytest.mark.parametrize(
    "line",
    [
        "",
        "not a log line",
        "2026-12-08 ERROR missing time",
        "2026-12-08 13:59:01 error lowercase level",
        "2026-12-08 13:59:01 ERROR",  # no message
        "2026-13-08 13:59:01 ERROR invalid month",
        "2026-12-08 25:00:00 ERROR invalid hour",
    ],
)
def test_parse_line_rejects_malformed(line):
    assert parse_line(line) is None


def test_parse_lines_counts_malformed_and_skips_blank():
    lines = [
        "2026-12-08 09:00:00 INFO ok",
        "",
        "garbage",
        "   ",
        "2026-12-08 09:01:00 ERROR boom",
    ]
    entries, malformed = parse_lines(lines)
    assert [e.level for e in entries] == ["INFO", "ERROR"]
    assert malformed == 1


def test_parse_file_sample_log():
    entries, malformed = parse_file(SAMPLE_LOG)
    assert len(entries) == 33
    assert malformed == 1


# --------------------------------------------------------------- counting

ENTRIES = [
    entry("2026-12-08 09:00:00", "INFO", "started"),
    entry("2026-12-08 09:05:00", "ERROR", "timeout"),
    entry("2026-12-08 09:10:00", "ERROR", "timeout"),
    entry("2026-12-08 13:00:00", "ERROR", "disk full"),
    entry("2026-12-08 13:30:00", "WARNING", "slow"),
    entry("2026-12-09 09:15:00", "ERROR", "timeout"),
]


def test_count_levels():
    counts = count_levels(ENTRIES)
    assert counts == {"INFO": 1, "WARNING": 1, "ERROR": 4}


def test_count_levels_includes_zero_counts():
    counts = count_levels([])
    assert counts == {"INFO": 0, "WARNING": 0, "ERROR": 0}


def test_top_error_messages_sorted_by_frequency():
    assert top_error_messages(ENTRIES) == [("timeout", 3), ("disk full", 1)]


def test_top_error_messages_respects_limit():
    assert top_error_messages(ENTRIES, limit=1) == [("timeout", 3)]


def test_top_error_messages_ignores_other_levels():
    only_info = [entry("2026-12-08 09:00:00", "INFO", "timeout")]
    assert top_error_messages(only_info) == []


def test_errors_by_hour_groups_across_days():
    # 09:xx errors on two different days are grouped into the same hour.
    assert errors_by_hour(ENTRIES) == [("09:00", 3), ("13:00", 1)]

