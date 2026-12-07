import json
import sys

from .html_fetcher import normalize_url
from .live_browser_audit import LiveBrowserAudit


MAX_OUTPUT_BYTES = 1024 * 1024


def main():

    raw = sys.stdin.read(8193)

    if len(raw) > 8192:
        raise ValueError("Invalid worker request.")

    data = json.loads(raw)

    if not isinstance(data, dict) or set(data) != {"url"}:
        raise ValueError("Invalid worker arguments.")

    url = normalize_url(data["url"])

    audit = LiveBrowserAudit().run(url)

    output = json.dumps(
        audit,
        ensure_ascii=True,
        allow_nan=False
    )

    if len(output.encode("utf-8")) > MAX_OUTPUT_BYTES:
        raise ValueError("Browser report size limit exceeded.")

    print(output)


if __name__ == "__main__":

    try:
        main()

    except Exception:

        print(
            "Browser audit could not be completed.",
            file=sys.stderr
        )

        raise SystemExit(1) from None
