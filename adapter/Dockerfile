FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
LABEL org.opencontainers.image.licenses="AGPL-3.0-or-later" \
      org.opencontainers.image.source="https://github.com/srcheng17/georelay"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ADAPTER_CACHE_DB=/data/cache.sqlite3
RUN groupadd --gid 10001 adapter && useradd --uid 10001 --gid adapter --no-create-home adapter \
    && mkdir /data && chown adapter:adapter /data
WORKDIR /app
COPY --chown=adapter:adapter __init__.py server.py model.py identity.py ./adapter/
COPY LICENSE /usr/share/doc/georelay-adapter/LICENSE
COPY --chmod=444 MODIFICATIONS.md /usr/share/doc/georelay-adapter/MODIFICATIONS.md
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2).read()"
CMD ["python", "-m", "adapter.server"]
