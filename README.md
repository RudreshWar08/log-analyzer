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

## Usage

Requires Python 3.9 or newer.

```
python log_analyzer.py LOGFILE [-o OUTPUT] [-n TOP]
```

| Option | Meaning | Default |
| --- | --- | --- |
| `LOGFILE` | Path to the log file to analyze | (required) |
| `-o`, `--output` | Path of the CSV file to write | `report.csv` |
| `-n`, `--top` | How many top errors and hours to list | `5` |

## Example run

```
$ python log_analyzer.py sample_logs/server.log -o report.csv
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

## How it works

The code in `log_analyzer.py` is split into small functions so each step can be tested on its own:

| Step | Function | Uses |
| --- | --- | --- |
| Parse | `parse_line`, `parse_lines`, `parse_file` | `re`, `datetime` |
| Count | `count_levels`, `top_error_messages`, `errors_by_hour` | `collections.Counter` |
| Output | `write_csv`, `print_summary` | `csv` |
| CLI | `build_parser`, `main` | `argparse` |

## Running the tests

```
pip install -r requirements-dev.txt
pytest -v
```

The tests in `tests/` cover the parsing and counting functions, including malformed lines,
invalid dates, empty input and grouping errors by hour across days. A GitHub Actions workflow
(`.github/workflows/tests.yml`) runs them on every push.

## Project layout

```
log-analyzer/
├── log_analyzer.py          # the tool
├── sample_logs/server.log   # sample log for the demo and tests
├── tests/test_log_analyzer.py
├── requirements-dev.txt     # pytest (tests only)
├── pytest.ini
└── .github/workflows/tests.yml
```
