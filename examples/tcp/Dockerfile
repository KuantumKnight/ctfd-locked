FROM python:3.11-slim-bookworm
WORKDIR /app
COPY examples/tcp/app.py /app/app.py
COPY examples/web/app.py /app/evidence.py
USER 1001:1001
EXPOSE 9000
CMD ["python", "app.py"]
