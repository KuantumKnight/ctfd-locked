FROM python:3.11-slim-bookworm
WORKDIR /app
COPY runner/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY runner /app/runner
COPY locked_core /app/locked_core
EXPOSE 9001
# Management-only process: requires local Docker socket access on the dedicated runner.
CMD ["uvicorn", "runner.app:app", "--host", "127.0.0.1", "--port", "9001", "--no-access-log"]
