FROM python:3.13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       iptables util-linux ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# WEBSITE_LINK_DEPENDENCIES_V1
RUN python -m pip install --no-cache-dir beautifulsoup4==4.15.0 soupsieve==4.1.4

WORKDIR /app

COPY website_testing /app/website_testing
COPY entrypoint.sh /app/entrypoint.sh

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

ENTRYPOINT ["/bin/sh", "/app/entrypoint.sh"]

CMD ["-m", "website_testing.html_fetcher"]
