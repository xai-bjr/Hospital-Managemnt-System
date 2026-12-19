FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt gunicorn

COPY . /app
WORKDIR /app/him-lan

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /home/app --create-home app \
    && mkdir -p /data /app/media /app/staticfiles \
    && chown -R app:app /app /data

USER app
EXPOSE 8000

CMD ["gunicorn", "hims_project.wsgi:application", "--bind=0.0.0.0:8000", "--workers=2", "--timeout=60"]
