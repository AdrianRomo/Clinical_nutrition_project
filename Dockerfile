# Nutrition Risk Queue — demo-ready image.
# Static assets (Tailwind build, htmx, Alpine, fonts) are pre-built and
# committed under nrq/static/, so no Node stage is needed.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /data

EXPOSE 8000

# Migrate, seed demo data only if the DB is empty (idempotent), then serve.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py shell -c 'from nrq.demo import ensure_seed; ensure_seed()' && python manage.py runserver 0.0.0.0:8000"]
