"""Log Analyzer: summarize a server log file and save the results to CSV.

Expected log line format:

    YYYY-MM-DD HH:MM:SS LEVEL message text

Example:

    2026-12-08 13:59:01 ERROR Database connection timed out

Lines that do not match this format are skipped and counted as malformed.
"""

import argparse
import csv
import re
import sys
from collections import Counter
from datetime import datetime
from typing import Iterable, List, NamedTuple, Optional, Tuple

LOG_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>[A-Z]+)\s+"
    r"(?P<message>.+?)\s*$"
)
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
MAIN_LEVELS = ("INFO", "WARNING", "ERROR")


class LogEntry(NamedTuple):
    timestamp: datetime
    level: str
    message: str


# ---------------------------------------------------------------- parsing

def parse_line(line: str) -> Optional[LogEntry]:
    """Parse one log line. Return a LogEntry, or None if the line is malformed."""
    match = LOG_PATTERN.match(line)
    if match is None:
        return None
    try:
        timestamp = datetime.strptime(match.group("timestamp"), TIMESTAMP_FORMAT)
    except ValueError:  # e.g. month 13 or hour 25
        return None
    return LogEntry(timestamp, match.group("level"), match.group("message"))


def parse_lines(lines: Iterable[str]) -> Tuple[List[LogEntry], int]:
    """Parse many lines. Return (entries, number of malformed lines).

    Blank lines are ignored and not counted as malformed.
    """
    entries: List[LogEntry] = []
    malformed = 0
    for line in lines:
        if not line.strip():
            continue
        entry = parse_line(line)
        if entry is None:
            malformed += 1
        else:
            entries.append(entry)
    return entries, malformed


def parse_file(path: str) -> Tuple[List[LogEntry], int]:
    """Read and parse a log file."""
    with open(path, encoding="utf-8", errors="replace") as handle:
        return parse_lines(handle)


# --------------------------------------------------------------- counting

def count_levels(entries: Iterable[LogEntry]) -> Counter:
    """Count entries per level. INFO, WARNING and ERROR are always present."""
    counts = Counter({level: 0 for level in MAIN_LEVELS})
    counts.update(entry.level for entry in entries)
    return counts


def top_error_messages(entries: Iterable[LogEntry], limit: int = 5) -> List[Tuple[str, int]]:
    """Return the most frequent ERROR messages as (message, count) pairs."""
    counts = Counter(entry.message for entry in entries if entry.level == "ERROR")
    return counts.most_common(limit)


def errors_by_hour(entries: Iterable[LogEntry], limit: int = 5) -> List[Tuple[str, int]]:
    """Return the hours of the day with the most errors, as ("HH:00", count) pairs."""
    counts = Counter(
        f"{entry.timestamp.hour:02d}:00" for entry in entries if entry.level == "ERROR"
    )
    return counts.most_common(limit)


# ----------------------------------------------------------------- output

def write_csv(
    path: str,
    level_counts: Counter,
    top_errors: List[Tuple[str, int]],
    busiest_hours: List[Tuple[str, int]],
) -> None:
    """Write all results to one CSV file with columns: section, item, count."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["section", "item", "count"])
        for level, count in level_counts.most_common():
            writer.writerow(["level_count", level, count])
        for message, count in top_errors:
            writer.writerow(["top_error", message, count])
        for hour, count in busiest_hours:
            writer.writerow(["errors_by_hour", hour, count])


def print_summary(level_counts, top_errors, busiest_hours, malformed) -> None:
    total = sum(level_counts.values())
    print(f"Parsed {total} entries ({malformed} malformed line(s) skipped)\n")
    print("Entries by level:")
    for level, count in level_counts.most_common():
        print(f"  {level:<8} {count}")
    print("\nMost frequent errors:")
    for message, count in top_errors or [("(none)", 0)]:
        print(f"  {count:>3}  {message}")
    print("\nHours with the most errors:")
    for hour, count in busiest_hours or [("(none)", 0)]:
        print(f"  {hour}  {count}")


# -------------------------------------------------------------------- CLI

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Summarize a server log file and save the results to CSV."
    )
    parser.add_argument("logfile", help="path to the log file to analyze")
    parser.add_argument(
        "-o", "--output", default="report.csv",
        help="path of the CSV file to write (default: report.csv)",
    )
    parser.add_argument(
        "-n", "--top", type=int, default=5,
        help="how many top errors and hours to list (default: 5)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.top < 1:
        print("error: --top must be at least 1", file=sys.stderr)
        return 2
    try:
        entries, malformed = parse_file(args.logfile)
    except OSError as exc:
        print(f"error: cannot read {args.logfile}: {exc.strerror}", file=sys.stderr)
        return 1

    level_counts = count_levels(entries)
    top_errors = top_error_messages(entries, args.top)
    busiest_hours = errors_by_hour(entries, args.top)

    print_summary(level_counts, top_errors, busiest_hours, malformed)
    try:
        write_csv(args.output, level_counts, top_errors, busiest_hours)
    except OSError as exc:
        print(f"error: cannot write {args.output}: {exc.strerror}", file=sys.stderr)
        return 1
    print(f"\nReport saved to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
