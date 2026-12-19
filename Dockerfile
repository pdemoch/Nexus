FROM python:3.12-slim
WORKDIR /srv
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ .
COPY frontend/ ./frontend/
USER 10001
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000"]
