# Build from the repository root:  docker build -f server/Dockerfile -t sertius-web .
# For Scaleway, ops/hosting.py builds it from a trimmed copy (no data/text, stage banner on dev and staging).
FROM python:3.12-slim
# take the operating system's security fixes now rather than waiting for a new base image (ops/MAINTENANCE.md)
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home app
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt
COPY server/ server/
COPY db/schema.sql db/schema.sql
# the scheduled tribunal job (server/rvvb_job.py) runs this image with its own command
COPY pipeline/rvvb_fetch.py pipeline/rvvb_fetch.py
COPY index.html compliance.html release.html release.js ops.html ops.js ./
COPY flags/ flags/
COPY data/ data/
ARG SX_VERSION=
ENV SX_VERSION=${SX_VERSION}
USER app
ENV SX_SITE_DIR=/app PORT=8000 FORWARDED_ALLOW_IPS=127.0.0.1
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/healthz')"
# init_db uses the table owner account (SX_SCHEMA_DATABASE_URL); the web server starts without it.
CMD ["sh", "-c", "python -m server.init_db && exec env -u SX_SCHEMA_DATABASE_URL uvicorn server.app:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS}\""]
