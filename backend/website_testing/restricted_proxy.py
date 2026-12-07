import subprocess
import sys
import re
import fcntl
import struct
import ipaddress
import os
import select
import socket
import socketserver
import threading
import time


ALLOWED_HOST = os.environ.get(
    "NEXUS_PROXY_TARGET", ""
).strip().lower()

MAX_CONNECTIONS = 8
MAX_BYTES = 8 * 1024 * 1024
MAX_SECONDS = 45

slots = threading.BoundedSemaphore(MAX_CONNECTIONS)


def resolve_public_host():

    # DYNAMIC_PROXY_TARGET_V1

    pattern = (
        r"(?=.{1,253}$)"
        r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?[.])+"
        r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?"
    )

    if not re.fullmatch(pattern, ALLOWED_HOST):
        raise ValueError("Invalid public hostname.")

    if ALLOWED_HOST.endswith((
        ".localhost", ".local", ".internal",
        ".onion", ".home.arpa", ".test",
        ".invalid", ".example"
    )):
        raise ValueError("Restricted hostname.")

    records = socket.getaddrinfo(
        ALLOWED_HOST + ".",
        443,
        socket.AF_INET,
        socket.SOCK_STREAM
    )

    addresses = {
        record[4][0]
        for record in records
    }

    if not addresses:
        raise ValueError("No public address available.")

    for address in addresses:

        ip = ipaddress.ip_address(address)

        if not ip.is_global or ip.is_multicast:
            raise ValueError("Non-public destination rejected.")

    return sorted(addresses)[0]


def reply(connection, status):

    connection.sendall(
        (
            "HTTP/1.1 " + status +
            "\r\nConnection: close\r\n"
            "Content-Length: 0\r\n\r\n"
        ).encode("ascii")
    )


class ProxyHandler(socketserver.BaseRequestHandler):

    def handle(self):

        if not slots.acquire(blocking=False):

            reply(self.request, "503 Service Unavailable")
            return

        try:

            self.process_request()

        except (OSError, ValueError):

            pass

        finally:

            slots.release()

    def process_request(self):

        client = self.request

        client.settimeout(5)

        raw = b""
        deadline = time.monotonic() + 5

        while b"\r\n\r\n" not in raw:

            if (
                len(raw) >= 8192
                or time.monotonic() > deadline
            ):

                reply(client, "400 Bad Request")
                return

            chunk = client.recv(1024)

            if not chunk:
                return

            raw += chunk

        header, remainder = raw.split(
            b"\r\n\r\n", 1
        )

        if remainder or len(header) > 8192:

            reply(client, "400 Bad Request")
            return

        line = header.split(
            b"\r\n", 1
        )[0].decode("ascii")

        parts = line.split()

        if len(parts) != 3:

            reply(client, "400 Bad Request")
            return

        method, target, version = parts

        if (
            method != "CONNECT"
            or target.lower() != ALLOWED_HOST + ":443"
            or version not in (
                "HTTP/1.0", "HTTP/1.1"
            )
        ):

            reply(client, "403 Forbidden")
            return

        upstream = socket.socket(
            socket.AF_INET,
            socket.SOCK_STREAM
        )

        try:

            upstream.settimeout(5)

            upstream.connect(
                (APPROVED_IP, 443)
            )

            client.sendall(
                b"HTTP/1.1 200 Connection Established\r\n\r\n"
            )

            self.relay(client, upstream)

        finally:

            upstream.close()

    def relay(self, client, upstream):

        transferred = 0

        deadline = time.monotonic() + MAX_SECONDS

        while (
            transferred < MAX_BYTES
            and time.monotonic() < deadline
        ):

            ready, _, _ = select.select(
                [client, upstream],
                [],
                [],
                1
            )

            for source in ready:

                data = source.recv(
                    min(65536, MAX_BYTES - transferred)
                )

                if not data:
                    return

                destination = (
                    upstream if source is client
                    else client
                )

                destination.sendall(data)

                transferred += len(data)

                if transferred >= MAX_BYTES:
                    return


class ProxyServer(socketserver.ThreadingTCPServer):

    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 8




def get_internal_bind_address():

    subnet = ipaddress.IPv4Network(
        os.environ["NEXUS_PROXY_SUBNET"]
    )

    addresses = []

    with socket.socket(
        socket.AF_INET,
        socket.SOCK_DGRAM
    ) as sock:

        for _, interface in socket.if_nameindex():

            try:

                result = fcntl.ioctl(
                    sock.fileno(),
                    0x8915,
                    struct.pack(
                        "256s",
                        interface.encode("ascii")[:15]
                    )
                )

                address = socket.inet_ntoa(result[20:24])

                if ipaddress.IPv4Address(address) in subnet:
                    addresses.append(address)

            except OSError:
                continue

    if len(addresses) != 1:
        raise ValueError("Internal proxy interface unavailable.")

    return addresses[0]




# PROXY_FIREWALL_V1

def configure_firewall(address):

    ip = ipaddress.IPv4Address(address)

    if not ip.is_global or ip.is_multicast:
        raise ValueError("Invalid firewall destination.")

    subnet = str(ipaddress.IPv4Network(
        os.environ["NEXUS_PROXY_SUBNET"]
    ))

    bind_address = get_internal_bind_address()

    def rule(*args):

        subprocess.run(
            ["iptables", "-w", "5", *args],
            check=True
        )

    for chain in ("INPUT", "OUTPUT", "FORWARD"):
        rule("-P", chain, "DROP")

    for chain in ("INPUT", "OUTPUT", "FORWARD"):
        rule("-F", chain)

    rule(
        "-A", "INPUT",
        "-s", subnet,
        "-d", bind_address,
        "-p", "tcp", "--dport", "3128",
        "-m", "conntrack",
        "--ctstate", "NEW,ESTABLISHED",
        "-j", "ACCEPT"
    )

    rule(
        "-A", "OUTPUT",
        "-s", bind_address,
        "-d", subnet,
        "-p", "tcp", "--sport", "3128",
        "-m", "conntrack",
        "--ctstate", "ESTABLISHED",
        "-j", "ACCEPT"
    )

    rule(
        "-A", "OUTPUT",
        "-d", address,
        "-p", "tcp", "--dport", "443",
        "-m", "conntrack",
        "--ctstate", "NEW,ESTABLISHED",
        "-j", "ACCEPT"
    )

    rule(
        "-A", "INPUT",
        "-s", address,
        "-p", "tcp", "--sport", "443",
        "-m", "conntrack",
        "--ctstate", "ESTABLISHED",
        "-j", "ACCEPT"
    )

    for chain in ("INPUT", "OUTPUT", "FORWARD"):

        subprocess.run(
            ["ip6tables", "-P", chain, "DROP"],
            check=True
        )

        subprocess.run(
            ["ip6tables", "-F", chain],
            check=True
        )

    print("PASS: Proxy firewall configured", flush=True)


def bootstrap_firewall():

    if os.getuid() != 0:
        raise RuntimeError("Firewall setup requires startup privileges.")

    address = resolve_public_host()

    configure_firewall(address)

    os.environ["NEXUS_PROXY_APPROVED_IP"] = address

    os.execvp(
        "setpriv",
        [
            "setpriv",
            "--reuid=65532",
            "--regid=65532",
            "--clear-groups",
            "--bounding-set=-all",
            "--inh-caps=-all",
            "--ambient-caps=-all",
            "--no-new-privs",
            sys.executable,
            "-u",
            __file__
        ]
    )


if __name__ == "__main__":

    if "--bootstrap" in sys.argv:
        bootstrap_firewall()

    if os.getuid() != 65532:
        raise RuntimeError("Proxy must run as non-root.")

    APPROVED_IP = os.environ["NEXUS_PROXY_APPROVED_IP"]

    approved = ipaddress.IPv4Address(APPROVED_IP)

    if not approved.is_global or approved.is_multicast:
        raise ValueError("Invalid approved address.")

    with open("/proc/self/status") as file:
        status = dict(
            line.split(":", 1)
            for line in file
            if ":" in line
        )

    for key in ("CapEff", "CapPrm", "CapBnd"):
        if int(status[key].strip(), 16) != 0:
            raise RuntimeError("Unexpected proxy capabilities.")

    if status["NoNewPrivs"].strip() != "1":
        raise RuntimeError("Privilege protection unavailable.")

    print("PASS: Proxy privileges removed", flush=True)


    with ProxyServer(
        (get_internal_bind_address(), 3128),
        ProxyHandler
    ) as server:

        print(
            "Restricted HTTPS proxy ready",
            flush=True
        )

        server.serve_forever()
