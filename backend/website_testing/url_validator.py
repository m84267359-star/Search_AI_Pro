import ipaddress
import re
import socket
from urllib.parse import urlsplit, urlunsplit


class URLValidationError(ValueError):
    """Raised when a website URL is invalid or unsafe."""


def is_public_ip(address):
    try:
        ip = ipaddress.ip_address(address)

        if isinstance(ip, ipaddress.IPv6Address):
            if ip.ipv4_mapped:
                ip = ip.ipv4_mapped

        return (
            ip.is_global
            and not ip.is_private
            and not ip.is_loopback
            and not ip.is_link_local
            and not ip.is_multicast
            and not ip.is_reserved
            and not ip.is_unspecified
        )

    except ValueError:
        return False


def validate_url(url):
    if not isinstance(url, str):
        raise URLValidationError("URL must be a string.")

    url = url.strip()

    if not url or len(url) > 2048:
        raise URLValidationError("Invalid URL length.")

    if any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise URLValidationError("Invalid URL characters.")

    if "\\" in url or any(c.isspace() for c in url):
        raise URLValidationError("Invalid URL characters.")

    if "://" not in url:
        url = "https://" + url

    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port

    except ValueError as exc:
        raise URLValidationError("Invalid website URL.") from exc

    if parsed.scheme not in ("http", "https"):
        raise URLValidationError("Only HTTP and HTTPS are allowed.")

    if not hostname:
        raise URLValidationError("Website hostname is required.")

    if parsed.username is not None or parsed.password is not None:
        raise URLValidationError("URL credentials are not allowed.")

    default_port = 443 if parsed.scheme == "https" else 80

    if port is not None and port != default_port:
        raise URLValidationError("Non-standard ports are not allowed.")

    hostname = hostname.lower().rstrip(".")

    if "%" in hostname:
        raise URLValidationError("Invalid hostname.")

    try:
        ipaddress.ip_address(hostname)

    except ValueError:
        pass

    else:
        raise URLValidationError(
            "Direct IP addresses are not allowed."
        )

    try:
        hostname = hostname.encode("idna").decode("ascii")

    except UnicodeError as exc:
        raise URLValidationError("Invalid hostname.") from exc

    if "." not in hostname or len(hostname) > 253:
        raise URLValidationError("A public domain name is required.")

    for label in hostname.split("."):
        if not re.fullmatch(
            r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",
            label
        ):
            raise URLValidationError("Invalid domain name.")

    if hostname.endswith((
        ".localhost",
        ".local",
        ".internal",
        ".test",
        ".invalid",
        ".onion",
        ".home.arpa"
    )):
        raise URLValidationError("Internal domains are not allowed.")

    try:
        records = socket.getaddrinfo(
            hostname + ".",
            default_port,
            type=socket.SOCK_STREAM
        )

    except OSError as exc:
        raise URLValidationError(
            "Unable to resolve website domain."
        ) from exc

    addresses = sorted({
        record[4][0] for record in records
    })

    if not addresses:
        raise URLValidationError("No IP addresses found.")

    for address in addresses:
        if not is_public_ip(address):
            raise URLValidationError(
                "Private or unsafe network destinations are blocked."
            )

    normalized_url = urlunsplit((
        parsed.scheme,
        hostname,
        parsed.path or "/",
        parsed.query,
        ""
    ))

    return {
        "valid": True,
        "url": normalized_url,
        "hostname": hostname,
        "scheme": parsed.scheme,
        "port": default_port,
        "ip_addresses": addresses
    }
