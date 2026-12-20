# Hostile targets for the SSRF test bed (stdlib only): "public" web, internal service, fake metadata, DNS, UDP sink.
ARG PYTHON_IMAGE=python:3.12.16-slim-trixie@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
FROM ${PYTHON_IMAGE}
COPY targets.py /srv/targets.py
ENTRYPOINT ["python", "-u", "/srv/targets.py"]
