FROM python:3.12-slim
WORKDIR /srv
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /bronze && chown 10001 /bronze
COPY backend/ .
USER 10001
