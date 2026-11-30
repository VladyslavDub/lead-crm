#!/bin/sh
# Runs before the web server (or worker) on every container start.
set -e

is_true() {
  case "$1" in [Tt]rue|1|[Yy]es|[Oo]n) return 0 ;; *) return 1 ;; esac
}

# The worker container skips migrations and seeding; the web container owns them.
if [ "$1" != "celery" ]; then
  python manage.py migrate --noinput

  # Demo mode: demo data is recreated on each start, so visitors always see a fresh CRM.
  if is_true "$DEMO_MODE"; then
    python manage.py seed_demo --reset
  fi

  # Free hosting without a separate worker service: run a small Celery worker
  # in the same container, next to Gunicorn.
  if is_true "$RUN_WORKER_IN_WEB"; then
    celery -A config worker --loglevel=INFO --concurrency=1 --pool=solo &
  fi
fi

exec "$@"
