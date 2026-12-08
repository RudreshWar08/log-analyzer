# Small image that runs the log analyzer. Usage:
#   docker build -t log-analyzer .
#   docker run --rm -v "$PWD:/data" log-analyzer /data/sample_logs/server.log -o /data/report.csv
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md log_analyzer.py ./
RUN pip install --no-cache-dir .

# Run as a normal user, not root.
RUN useradd --create-home analyzer
USER analyzer
WORKDIR /data

ENTRYPOINT ["log-analyzer"]
CMD ["--help"]
