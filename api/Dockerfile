FROM python:3.11-slim

# sqlite3 CLI — backup.sh'ın "docker exec kidaily-api sqlite3 ... .backup" komutu
# için gerekli (python3'ün kendi sqlite3 modülü CLI aracını sağlamaz).
RUN apt-get update && apt-get install -y --no-install-recommends sqlite3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY schema.sql .
COPY data ./data
COPY scripts ./scripts
COPY templates ./templates

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
