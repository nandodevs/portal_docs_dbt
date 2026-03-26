FROM python:3.11-slim

# Instala git (necessário para alguns pacotes dbt) e media-types (para corrigir MIME types)
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
