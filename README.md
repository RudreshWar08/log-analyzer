# Log Analyzer

A small command-line tool that reads a server log file and tells you what went wrong and when.
It counts entries by level, lists the most frequent error messages, finds the hours with the
most errors, and saves everything to a CSV file.

Written in Python 3 using **only the standard library**, so there is nothing to install to run it.

## Features

- Counts log entries by level (`INFO`, `WARNING`, `ERROR`, plus any other level it finds)
- Lists the most frequent `ERROR` messages
- Shows which hours of the day had the most errors
- Skips malformed lines safely and reports how many were skipped
- Prints a readable summary and saves the results to one CSV file
- Filters by level (`--level ERROR`) and by time window (`--since`, `--until`)
- Streams the file line by line, so huge logs use very little memory (`--progress` shows a line count)
- Installs as a real `log-analyzer` command with `pip install .`, or runs in Docker
- Type-checked with mypy, linted with ruff, and tested with pytest in GitHub Actions

## Log format

Each line must look like this:

```
YYYY-MM-DD HH:MM:SS LEVEL message text
```

For example:

```
2026-12-08 13:59:01 ERROR Database connection timed out
```

The level must be uppercase. Blank lines are ignored. Lines that do not match the format
(or have an impossible date or time) are skipped and counted as malformed.

## Install

Requires Python 3.10 or newer. From the project folder:

```
pip install .
```

This adds a `log-analyzer` command to your terminal. You can also skip installing and run
`python log_analyzer.py ...` instead of `log-analyzer ...`.

## Usage

```
log-analyzer LOGFILE [-o OUTPUT] [-n TOP] [-l LEVEL] [--since TIME] [--until TIME] [--progress]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `LOGFILE` | Path to the log file to analyze | (required) |
| `-o`, `--output` | Path of the CSV file to write | `report.csv` |
| `-n`, `--top` | How many top errors and hours to list | `5` |
| `-l`, `--level` | Only count this level (`INFO`, `WARNING`, `ERROR`). Repeat to keep several | all levels |
| `--since` | Only count entries at or after this time | no limit |
| `--until` | Only count entries before this time. A date alone includes that whole day | no limit |
| `--progress` | Print a line count every 100,000 lines while reading | off |

`TIME` is `YYYY-MM-DD` or `"YYYY-MM-DD HH:MM:SS"` (quote it, because of the space).

Examples:

```
# Only errors from the morning of 8 December
log-analyzer server.log --level ERROR --since "2026-12-08 06:00:00" --until "2026-12-08 12:00:00"

# Warnings and errors from one whole day
log-analyzer server.log -l WARNING -l ERROR --since 2026-12-08 --until 2026-12-08

# A huge file, with progress
log-analyzer huge.log --progress
```

## Example run

```
$ log-analyzer sample_logs/server.log -o report.csv
Parsed 33 entries (1 malformed line(s) skipped)

Entries by level:
  INFO     18
  ERROR    9
  WARNING  6

Most frequent errors:
    4  Database connection timed out
    3  Payment service returned 503
    1  Null value in field customer_id
    1  Disk full: could not write to /var/log/app

Hours with the most errors:
  13:00  4
  09:00  3
  15:00  1
  16:00  1

Report saved to report.csv
```

`report.csv`:

```
section,item,count
level_count,INFO,18
level_count,ERROR,9
level_count,WARNING,6
top_error,Database connection timed out,4
top_error,Payment service returned 503,3
top_error,Null value in field customer_id,1
top_error,Disk full: could not write to /var/log/app,1
errors_by_hour,13:00,4
errors_by_hour,09:00,3
errors_by_hour,15:00,1
errors_by_hour,16:00,1
```

The CSV uses one `section,item,count` layout so it opens cleanly in Excel or Google Sheets
and can be filtered by section.

## Large files

The tool never loads the whole file. Python reads an open file one line at a time, and the
tool only keeps running totals (counters), not the lines themselves. On a test log of
2,000,000 lines (57 MB), it finished in about 10 seconds and used about 14 MB of memory.
The memory use stays about the same however big the file gets.

## Run with Docker

```
docker build -t log-analyzer .
docker run --rm -v "$PWD:/data" log-analyzer /data/sample_logs/server.log -o /data/report.csv
```

`-v "$PWD:/data"` shares your current folder with the container, so it can read the log
and write the CSV back next to it.

## How it works

The code in `log_analyzer.py` is split into small functions so each step can be tested on its own:

| Step | Code | Uses |
| --- | --- | --- |
| Parse | `parse_line`, `parse_time_arg` | `re`, `datetime` |
| Filter | `EntryFilter` | |
| Count | `Report` (running totals), `analyze`, `analyze_file` | `collections.Counter` |
| Output | `write_csv`, `print_summary` | `csv` |
| CLI | `build_parser`, `main` | `argparse` |

## Development

```
pip install -r requirements-dev.txt
pytest -v      # run the tests
ruff check .   # lint: style problems and likely bugs
mypy           # type check: checks the type hints are consistent
```

The tests in `tests/` cover parsing, malformed lines, invalid dates, filtering, counting,
streaming from a generator, progress reporting, CSV output and the command itself.
The GitHub Actions workflow (`.github/workflows/tests.yml`) runs ruff, mypy and the tests
on Python 3.10 and 3.13 on every push, then installs the package and runs the command.

## Project layout

```
log-analyzer/
├── log_analyzer.py          # the tool
├── pyproject.toml           # package info, the log-analyzer command, ruff/mypy/pytest settings
├── Dockerfile               # container image
├── sample_logs/server.log   # sample log for the demo and tests
├── tests/test_log_analyzer.py
├── requirements-dev.txt     # pytest, ruff, mypy (development only)
└── .github/workflows/tests.yml
```
