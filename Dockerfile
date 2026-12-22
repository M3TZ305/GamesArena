FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY manage.py ./
COPY apps apps
COPY gamearena gamearena
COPY templates templates
COPY static static
COPY deploy deploy
RUN SECRET_KEY=build-only python manage.py collectstatic --noinput --verbosity 0
USER 10001:10001
CMD ["sh", "-c", "exec gunicorn gamearena.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 4 --timeout 60 --error-logfile -"]
