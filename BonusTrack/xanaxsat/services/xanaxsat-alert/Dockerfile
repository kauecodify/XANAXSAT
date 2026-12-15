FROM python:3.11-slim

WORKDIR /app
COPY xanaxsat-alert/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY xanaxsat-alert/ ./

ENV PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
