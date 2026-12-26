FROM python:3.13-slim
WORKDIR /app
COPY . /app
ENV HOST=0.0.0.0 PORT=8000 DB_PATH=/app/data/rescue.sqlite3 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python", "app.py"]
