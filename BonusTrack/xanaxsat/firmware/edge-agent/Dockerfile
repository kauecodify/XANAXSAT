FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . ./

ENV PYTHONUNBUFFERED=1 \
    XANAXSAT_SIM=1 \
    XANAXSAT_NATS_URL=nats://nats:4222

CMD ["python", "main.py"]
