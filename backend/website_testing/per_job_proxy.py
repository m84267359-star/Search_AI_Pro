import ipaddress
import json
import subprocess
import time
import logging

from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from .html_fetcher import normalize_url


ROOT = Path(__file__).resolve().parents[2]

PROXY_FILE = (
    ROOT / "backend" / "website_testing" /
    "restricted_proxy.py"
)

PROXY_IMAGE = "nexus-website-worker:1.0"


class ProxySetupError(RuntimeError):
    pass


def docker(*args, timeout=20):

    try:

        result = subprocess.run(
            ["docker", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout
        )

    except (OSError, subprocess.TimeoutExpired):

        raise ProxySetupError(
            "Docker operation unavailable."
        ) from None

    if result.returncode != 0:

        raise ProxySetupError(
            "Docker operation failed: " + args[0]
        )

    return result.stdout.strip()


def cleanup(*args):

    try:
        docker(*args, timeout=15)

    except ProxySetupError:
        logging.warning(
            "Temporary browser resource cleanup failed."
        )


def wait_for_proxy(name):

    deadline = time.monotonic() + 20

    while time.monotonic() < deadline:

        state = docker(
            "inspect", name,
            "--format", "{{.State.Running}}"
        )

        if state != "true":
            raise ProxySetupError("Proxy stopped unexpectedly.")

        logs = docker("logs", name)

        if "Restricted HTTPS proxy ready" in logs:
            return

        time.sleep(0.5)

    raise ProxySetupError("Proxy startup timeout.")


@contextmanager
def job_proxy(url):

    url = normalize_url(url)
    hostname = urlsplit(url).hostname

    job_id = uuid4().hex[:16]

    internal = "nexus-job-in-" + job_id
    egress = "nexus-job-out-" + job_id
    proxy = "nexus-job-proxy-" + job_id

    label = "nexus.browser-job=" + job_id

    internal_created = False
    egress_created = False
    proxy_created = False

    try:

        docker(
            "network", "create",
            "--driver", "bridge",
            "--internal",
            "--ipv6=false",
            "--opt",
            "com.docker.network.bridge.gateway_mode_ipv4=isolated",
            "--label", label,
            internal
        )

        internal_created = True

        info = json.loads(
            docker("network", "inspect", internal)
        )[0]

        if (
            info.get("Internal") is not True
            or info.get("EnableIPv6") is not False
            or info.get("Options", {}).get(
                "com.docker.network.bridge.gateway_mode_ipv4"
            ) != "isolated"
        ):
            raise ProxySetupError(
                "Required network isolation unavailable."
            )

        subnets = [
            config["Subnet"]
            for config in info["IPAM"]["Config"]
            if ipaddress.ip_network(
                config["Subnet"]
            ).version == 4
        ]

        if len(subnets) != 1:
            raise ProxySetupError("Invalid isolated network.")

        subnet = subnets[0]

        docker(
            "network", "create",
            "--driver", "bridge",
            "--ipv6=false",
            "--label", label,
            egress
        )

        egress_created = True

        docker(
            "create",
            "--name", proxy,
            "--label", label,
            "--network", internal,
            "--read-only",
            # PROXY_FIREWALL_STARTUP_V1
            "--user", "0:0",
            "--memory", "64m",
            "--cpus", "0.25",
            "--pids-limit", "32",
            "--cap-drop", "ALL",
            "--cap-add", "NET_ADMIN",
            "--cap-add", "SETUID",
            "--cap-add", "SETGID",
            "--cap-add", "SETPCAP",
            "--security-opt", "no-new-privileges",
            "--dns", "1.1.1.1",
            "--env", "NEXUS_PROXY_TARGET=" + hostname,
            "--env", "NEXUS_PROXY_SUBNET=" + subnet,
            "--env", "PYTHONDONTWRITEBYTECODE=1",
            "--mount",
            "type=bind,source=" + str(PROXY_FILE)
            + ",target=/app/restricted_proxy.py,readonly",
            "--pull", "never",
            "--entrypoint", "python",
            PROXY_IMAGE,
            "-u", "/app/restricted_proxy.py",
            "--bootstrap"
        )

        proxy_created = True

        docker(
            "network", "connect",
            "--gw-priority", "1",
            egress,
            proxy
        )

        docker("start", proxy)

        wait_for_proxy(proxy)

        networks = json.loads(
            docker(
                "inspect", proxy,
                "--format",
                "{{json .NetworkSettings.Networks}}"
            )
        )

        address = networks[internal]["IPAddress"]

        if ipaddress.IPv4Address(address) not in (
            ipaddress.IPv4Network(subnet)
        ):
            raise ProxySetupError("Invalid proxy address.")

        yield {
            "job_id": job_id,
            "network": internal,
            "proxy_url": f"http://{address}:3128",
            "hostname": hostname
        }

    finally:

        if proxy_created:
            cleanup("rm", "-f", proxy)

        if egress_created:
            cleanup("network", "rm", egress)

        if internal_created:
            cleanup("network", "rm", internal)
