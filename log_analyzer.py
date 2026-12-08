"""Log Analyzer: summarize a server log file and save the results to CSV.

Expected log line format:

    YYYY-MM-DD HH:MM:SS LEVEL message text

Example:

    2026-12-08 13:59:01 ERROR Database connection timed out

Lines that do not match this format are skipped and counted as malformed.

The file is read one line at a time and only running totals are kept in
memory, so a multi-gigabyte log needs about as much memory as a small one.
"""

import argparse
import csv
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from typing import Callable, Iterable, List, NamedTuple, Optional, Sequence, Tuple

LOG_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>[A-Z]+)\s+"
    r"(?P<message>.+?)\s*$"
)
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
DATE_FORMAT = "%Y-%m-%d"
MAIN_LEVELS = ("INFO", "WARNING", "ERROR")
DEFAULT_PROGRESS_EVERY = 100_000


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


def parse_time_arg(value: str, end_of_day: bool = False) -> datetime:
    """Turn a --since/--until value into a datetime.

    Accepts "YYYY-MM-DD" or "YYYY-MM-DD HH:MM:SS". A date on its own means the
    start of that day, or (with end_of_day=True) the start of the next day, so
    --until 2026-12-08 includes everything on 8 December.
    """
    try:
        return datetime.strptime(value, TIMESTAMP_FORMAT)
    except ValueError:
        pass
    try:
        day = datetime.strptime(value, DATE_FORMAT)
    except ValueError:
        raise ValueError(
            f"invalid date {value!r}: use YYYY-MM-DD or 'YYYY-MM-DD HH:MM:SS'"
        ) from None
    return day + timedelta(days=1) if end_of_day else day


# -------------------------------------------------------------- filtering

class EntryFilter(NamedTuple):
    """Which entries to keep. None means "no limit" for that field."""

    levels: Optional[Sequence[str]] = None
    since: Optional[datetime] = None  # inclusive
    until: Optional[datetime] = None  # exclusive

    def matches(self, entry: LogEntry) -> bool:
        if self.levels and entry.level not in self.levels:
            return False
        if self.since is not None and entry.timestamp < self.since:
            return False
        if self.until is not None and entry.timestamp >= self.until:
            return False
        return True


NO_FILTER = EntryFilter()  # keeps every entry


# --------------------------------------------------------------- counting

class Report:
    """Running totals for a log. Entries are counted one at a time with add().

    Nothing but the totals is stored, which is what lets the tool handle
    files that are larger than the computer's memory.
    """

    def __init__(self, levels: Sequence[str] = MAIN_LEVELS) -> None:
        # Start the expected levels at 0 so they always appear in the output.
        self.level_counts: Counter[str] = Counter({level: 0 for level in levels})
        self.error_messages: Counter[str] = Counter()
        self.error_hours: Counter[str] = Counter()
        self.lines_read = 0
        self.malformed = 0
        self.filtered_out = 0

    def add(self, entry: LogEntry) -> None:
        """Count one entry."""
        self.level_counts[entry.level] += 1
        if entry.level == "ERROR":
            self.error_messages[entry.message] += 1
            self.error_hours[f"{entry.timestamp.hour:02d}:00"] += 1

    @property
    def total_entries(self) -> int:
        return sum(self.level_counts.values())

    def top_errors(self, limit: int = 5) -> List[Tuple[str, int]]:
        """The most frequent ERROR messages as (message, count) pairs."""
        return self.error_messages.most_common(limit)

    def busiest_hours(self, limit: int = 5) -> List[Tuple[str, int]]:
        """The hours of the day with the most errors, as ("HH:00", count) pairs.

        Hours are grouped across days, so 09:xx on Monday and Tuesday add up.
        """
        return self.error_hours.most_common(limit)


ProgressCallback = Callable[[int], None]


def analyze(
    lines: Iterable[str],
    entry_filter: EntryFilter = NO_FILTER,
    progress: Optional[ProgressCallback] = None,
    progress_every: int = DEFAULT_PROGRESS_EVERY,
) -> Report:
    """Read lines one by one and return a Report.

    Blank lines are ignored. Malformed lines and lines removed by the filter
    are counted but not analyzed. If progress is given, it is called with the
    number of lines read so far, every progress_every lines.
    """
    report = Report(entry_filter.levels or MAIN_LEVELS)
    for line in lines:
        report.lines_read += 1
        if progress is not None and report.lines_read % progress_every == 0:
            progress(report.lines_read)
        if not line.strip():
            continue
        entry = parse_line(line)
        if entry is None:
            report.malformed += 1
        elif entry_filter.matches(entry):
            report.add(entry)
        else:
            report.filtered_out += 1
    return report


def analyze_file(
    path: str,
    entry_filter: EntryFilter = NO_FILTER,
    progress: Optional[ProgressCallback] = None,
    progress_every: int = DEFAULT_PROGRESS_EVERY,
) -> Report:
    """Open a log file and analyze it without loading the whole file into memory.

    Looping over an open file yields one line at a time, so only the current
    line is held in memory.
    """
    with open(path, encoding="utf-8", errors="replace") as handle:
        return analyze(handle, entry_filter, progress, progress_every)


# ----------------------------------------------------------------- output

def write_csv(path: str, report: Report, top: int = 5) -> None:
    """Write all results to one CSV file with columns: section, item, count."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["section", "item", "count"])
        for level, count in report.level_counts.most_common():
            writer.writerow(["level_count", level, count])
        for message, count in report.top_errors(top):
            writer.writerow(["top_error", message, count])
        for hour, count in report.busiest_hours(top):
            writer.writerow(["errors_by_hour", hour, count])


def print_summary(report: Report, top: int = 5) -> None:
    skipped = f"{report.malformed} malformed line(s) skipped"
    if report.filtered_out:
        skipped += f", {report.filtered_out} filtered out"
    print(f"Parsed {report.total_entries} entries ({skipped})\n")
    print("Entries by level:")
    for level, count in report.level_counts.most_common():
        print(f"  {level:<8} {count}")
    print("\nMost frequent errors:")
    for message, count in report.top_errors(top) or [("(none)", 0)]:
        print(f"  {count:>3}  {message}")
    print("\nHours with the most errors:")
    for hour, count in report.busiest_hours(top) or [("(none)", 0)]:
        print(f"  {hour}  {count}")


def print_progress(lines_read: int) -> None:
    # Progress goes to stderr so it never mixes with the real results.
    print(f"  ...read {lines_read:,} lines", file=sys.stderr, flush=True)


# -------------------------------------------------------------------- CLI

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="log-analyzer",
        description="Summarize a server log file and save the results to CSV.",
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
    parser.add_argument(
        "-l", "--level", action="append", choices=MAIN_LEVELS, metavar="LEVEL",
        help="only count this level (INFO, WARNING or ERROR); repeat to keep several",
    )
    parser.add_argument(
        "--since", metavar="TIME",
        help="only count entries at or after TIME (YYYY-MM-DD or 'YYYY-MM-DD HH:MM:SS')",
    )
    parser.add_argument(
        "--until", metavar="TIME",
        help="only count entries before TIME; a date alone includes that whole day",
    )
    parser.add_argument(
        "--progress", action="store_true",
        help=f"print a line count every {DEFAULT_PROGRESS_EVERY:,} lines (for big files)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.top < 1:
        parser.error("--top must be at least 1")
    try:
        since = parse_time_arg(args.since) if args.since else None
        until = parse_time_arg(args.until, end_of_day=True) if args.until else None
    except ValueError as exc:
        parser.error(str(exc))
    if since and until and since >= until:
        parser.error("--since must be earlier than --until")

    entry_filter = EntryFilter(levels=args.level, since=since, until=until)
    progress = print_progress if args.progress else None
    try:
        report = analyze_file(args.logfile, entry_filter, progress)
    except OSError as exc:
        print(f"error: cannot read {args.logfile}: {exc.strerror}", file=sys.stderr)
        return 1

    print_summary(report, args.top)
    try:
        write_csv(args.output, report, args.top)
    except OSError as exc:
        print(f"error: cannot write {args.output}: {exc.strerror}", file=sys.stderr)
        return 1
    print(f"\nReport saved to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
