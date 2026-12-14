FROM python:3.11-slim

WORKDIR /app
COPY api/requirements.txt ./api/requirements.txt
RUN pip install --no-cache-dir -r api/requirements.txt

COPY ingestion/__init__.py ./ingestion/__init__.py
COPY ingestion/config.py ./ingestion/config.py
COPY api ./api

ENV PYTHONPATH=/app
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
