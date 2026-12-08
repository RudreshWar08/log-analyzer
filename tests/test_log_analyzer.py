import csv
import os
from datetime import datetime

import pytest

from log_analyzer import (
    EntryFilter,
    LogEntry,
    Report,
    analyze,
    analyze_file,
    main,
    parse_line,
    parse_time_arg,
    write_csv,
)

SAMPLE_LOG = os.path.join(os.path.dirname(__file__), "..", "sample_logs", "server.log")


def entry(timestamp: str, level: str, message: str) -> LogEntry:
    return LogEntry(datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S"), level, message)


LINES = [
    "2026-12-08 09:00:00 INFO started",
    "2026-12-08 09:05:00 ERROR timeout",
    "2026-12-08 09:10:00 ERROR timeout",
    "2026-12-08 13:00:00 ERROR disk full",
    "2026-12-08 13:30:00 WARNING slow",
    "2026-12-09 09:15:00 ERROR timeout",
]


# ---------------------------------------------------------------- parsing

def test_parse_line_valid():
    result = parse_line("2026-12-08 13:59:01 ERROR Database connection timed out\n")
    assert result == entry("2026-12-08 13:59:01", "ERROR", "Database connection timed out")


def test_parse_line_keeps_message_with_spaces_and_symbols():
    result = parse_line("2026-12-08 08:22:05 WARNING Slow response from /api/orders (1250 ms)")
    assert result is not None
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


def test_parse_time_arg_date_and_datetime():
    assert parse_time_arg("2026-12-08") == datetime(2026, 12, 8)
    assert parse_time_arg("2026-12-08 13:30:00") == datetime(2026, 12, 8, 13, 30)


def test_parse_time_arg_end_of_day_includes_whole_day():
    assert parse_time_arg("2026-12-08", end_of_day=True) == datetime(2026, 12, 9)
    # An exact time is used as given.
    assert parse_time_arg("2026-12-08 13:30:00", end_of_day=True) == datetime(2026, 12, 8, 13, 30)


def test_parse_time_arg_rejects_bad_value():
    with pytest.raises(ValueError):
        parse_time_arg("08/12/2026")


# --------------------------------------------------------------- counting

def test_analyze_counts_levels():
    report = analyze(LINES)
    assert report.level_counts == {"INFO": 1, "WARNING": 1, "ERROR": 4}
    assert report.total_entries == 6


def test_analyze_includes_zero_counts_for_main_levels():
    assert analyze([]).level_counts == {"INFO": 0, "WARNING": 0, "ERROR": 0}


def test_analyze_counts_malformed_and_skips_blank():
    report = analyze(["2026-12-08 09:00:00 INFO ok", "", "garbage", "   "])
    assert report.total_entries == 1
    assert report.malformed == 1
    assert report.lines_read == 4


def test_top_errors_sorted_by_frequency():
    assert analyze(LINES).top_errors() == [("timeout", 3), ("disk full", 1)]


def test_top_errors_respects_limit():
    assert analyze(LINES).top_errors(limit=1) == [("timeout", 3)]


def test_top_errors_ignores_other_levels():
    report = Report()
    report.add(entry("2026-12-08 09:00:00", "INFO", "timeout"))
    assert report.top_errors() == []


def test_busiest_hours_groups_across_days():
    # 09:xx errors on two different days are grouped into the same hour.
    assert analyze(LINES).busiest_hours() == [("09:00", 3), ("13:00", 1)]


def test_analyze_file_sample_log():
    report = analyze_file(SAMPLE_LOG)
    assert report.total_entries == 33
    assert report.malformed == 1


# -------------------------------------------------------------- filtering

def test_filter_by_level():
    report = analyze(LINES, EntryFilter(levels=["ERROR"]))
    assert report.level_counts == {"ERROR": 4}
    assert report.filtered_out == 2


def test_filter_by_several_levels():
    report = analyze(LINES, EntryFilter(levels=["INFO", "WARNING"]))
    assert report.level_counts == {"INFO": 1, "WARNING": 1}
    assert report.top_errors() == []


def test_filter_since_is_inclusive_and_until_is_exclusive():
    flt = EntryFilter(since=datetime(2026, 12, 8, 9, 5), until=datetime(2026, 12, 8, 13, 0))
    report = analyze(LINES, flt)
    assert report.total_entries == 2  # 09:05 and 09:10, not 13:00


def test_filter_single_day():
    flt = EntryFilter(since=parse_time_arg("2026-12-09"), until=parse_time_arg("2026-12-09", True))
    assert analyze(LINES, flt).total_entries == 1


# --------------------------------------------------------------- streaming

def test_analyze_reads_lazily_from_a_generator():
    # A generator can only be read once and never exists as a full list,
    # just like a huge file. analyze() must work with it.
    def generate(n):
        for i in range(n):
            yield f"2026-12-08 10:00:00 ERROR error {i % 3}\n"

    report = analyze(generate(10_000))
    assert report.level_counts["ERROR"] == 10_000
    assert report.top_errors(1)[0][1] == 3334


def test_progress_callback_called_every_n_lines():
    seen = []
    analyze(["2026-12-08 10:00:00 INFO x"] * 25, progress=seen.append, progress_every=10)
    assert seen == [10, 20]


# ----------------------------------------------------------------- output

def test_write_csv(tmp_path):
    out = tmp_path / "report.csv"
    write_csv(str(out), analyze(LINES), top=1)
    with open(out, newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["section", "item", "count"]
    assert ["top_error", "timeout", "3"] in rows
    assert ["errors_by_hour", "09:00", "3"] in rows
    assert sum(1 for row in rows if row[0] == "top_error") == 1


# -------------------------------------------------------------------- CLI

def test_main_end_to_end(tmp_path, capsys):
    out = tmp_path / "r.csv"
    assert main([SAMPLE_LOG, "-o", str(out), "--level", "ERROR"]) == 0
    assert "ERROR    9" in capsys.readouterr().out
    assert out.exists()


def test_main_missing_file(tmp_path):
    assert main([str(tmp_path / "nope.log"), "-o", str(tmp_path / "r.csv")]) == 1


def test_main_rejects_bad_date(tmp_path):
    with pytest.raises(SystemExit):
        main([SAMPLE_LOG, "--since", "yesterday"])
