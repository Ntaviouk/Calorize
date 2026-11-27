# --- stage 1: build the SPA
FROM node:lts AS frontend
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- stage 2: python runtime
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /build/frontend/dist /app/frontend/dist
ENV FRONTEND_DIST=/app/frontend/dist \
    DATABASE_URL=sqlite:////app/backend/data/calorize.db \
    DATA_DIR=/app/backend/data \
    COOKIE_SECURE=true
VOLUME /app/backend/data
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
