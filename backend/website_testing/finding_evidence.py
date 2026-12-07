import re
from html import escape
from urllib.parse import urlsplit

from bs4 import Tag


def build_evidence(element):

    if not isinstance(element, Tag):
        return {}

    parts = []
    current = element

    while isinstance(current, Tag) and current.name != "[document]":

        name = current.name

        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", name):
            break

        position = 1

        for sibling in current.previous_siblings:

            if isinstance(sibling, Tag) and sibling.name == name:
                position += 1

            if position > 2000:
                return {"evidence_note": "Element position exceeds limit."}

        parts.append(f"{name}:nth-of-type({position})")

        current = current.parent

        if len(parts) >= 30:
            return {"evidence_note": "Element depth exceeds limit."}

    selector = " > ".join(reversed(parts))

    attributes = []

    for key in (
        "href", "src", "alt", "title",
        "aria-label", "aria-labelledby",
        "type", "role", "tabindex"
    ):

        if not element.has_attr(key):
            continue

        value = element.get(key)

        if key in ("href", "src"):

            try:

                parsed = urlsplit(str(value))

                if (
                    parsed.scheme not in ("", "http", "https")
                    or parsed.username is not None
                    or parsed.password is not None
                ):
                    value = "[redacted]"

                else:
                    value = parsed._replace(
                        query="", fragment=""
                    ).geturl()

            except ValueError:

                value = "[redacted]"

        else:

            value = "[present]" if value else ""

        value = "".join(
            c for c in str(value) if c.isprintable()
        )[:120]

        attributes.append(
            f'{key}="{escape(value, quote=True)}"'
        )

    opening = "<" + element.name

    if attributes:
        opening += " " + " ".join(attributes)

    opening += ">"

    return {
        "selector": selector[:800],
        "source_line": getattr(element, "sourceline", None),
        "html_evidence": opening[:1000],
        "evidence_mode": "sanitized_static_html"
    }
