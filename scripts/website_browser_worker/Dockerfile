FROM python:3.13-slim-bookworm

ARG PLAYWRIGHT_VERSION=1.65.2

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
ENV HOME=/tmp

RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir playwright==${PLAYWRIGHT_VERSION}

RUN python -m playwright install --with-deps chromium \
    && chmod -R a+rX /ms-playwright \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY website_testing /app/website_testing

USER 65532:65532

ENTRYPOINT ["python", "-m", "website_testing.browser_worker"]
