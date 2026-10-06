FROM python:3.11-slim-bookworm
WORKDIR /app
COPY examples/web/app.py /app/app.py
USER 1001:1001
EXPOSE 8080
CMD ["python", "app.py"]
