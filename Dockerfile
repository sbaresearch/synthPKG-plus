FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Install the package first so dependency layers cache across code edits.
COPY pyproject.toml README.md ./
COPY privpkg ./privpkg
RUN pip install -e ".[viewer]"

# The viewer runs from source (it is not a distributed package).
COPY viewer ./viewer
COPY scripts ./scripts
COPY ontology ./ontology
# Bundled OSM cache: without it the offline persona (-a retiree -l AT --seed 18) is grounded differently.
COPY assets/osm_cache_mini ./assets/osm_cache_mini

# Run as any non-root UID (docker run --user): HOME and the OSM cache (.osm_cache, relative to /app) must be writable.
ENV HOME=/tmp MPLCONFIGDIR=/tmp/.mpl XDG_CACHE_HOME=/tmp/.cache
RUN mkdir -p /app/.osm_cache && chmod 777 /app /app/.osm_cache

ENV SYNTHPKG_OUT_DIR=/data/out VIEWER_HOST=0.0.0.0
VOLUME ["/data/out"]
EXPOSE 8000
CMD ["python", "-m", "viewer"]
