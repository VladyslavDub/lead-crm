# One image for the whole app: Node builds the React frontend,
# Django (Gunicorn + WhiteNoise) serves the API and the built frontend from one origin.
# The same image runs the Celery worker (docker-compose `worker` service).

# ---------- 1. Frontend build ----------
FROM node:22-alpine AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ENV VITE_API_URL=/api
RUN npm run build

# ---------- 2. Backend runtime ----------
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/ ./
COPY --from=frontend /app/dist ./frontend_dist

# Static files are collected at build time; the values below are used only for this step.
RUN SECRET_KEY=build-only-key WEBHOOK_SECRET=build-only DEBUG=False python manage.py collectstatic --noinput

RUN useradd --create-home --uid 1000 app && chown -R app /app
USER app

EXPOSE 8000
ENTRYPOINT ["sh", "./docker-entrypoint.sh"]
# Hosting providers pass the port in $PORT; 8000 locally.
CMD ["sh", "-c", "gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --access-logfile -"]
