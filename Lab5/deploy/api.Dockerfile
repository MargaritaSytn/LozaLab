# Production image of the server part, built from the code of Lab3.
# Unlike the development image, it leaves local files and secrets out
# (see api.Dockerfile.dockerignore) and trusts the client address sent by the proxy.
FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home vcms && mkdir -p /srv/media /srv/backups \
    && chown vcms /srv/media /srv/backups
USER vcms
EXPOSE 8000
# The API is reachable only from nginx on the internal network, so the forwarded
# client address can be trusted; the audit log then records the real address.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
