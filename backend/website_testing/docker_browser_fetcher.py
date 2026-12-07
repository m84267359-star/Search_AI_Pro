# BOUNDED_BROWSER_OUTPUT_V1
from .worker_process import bounded_worker_run
import json
import os
import subprocess
import threading

from pathlib import Path
from uuid import uuid4

from .html_fetcher import normalize_url
from .per_job_proxy import job_proxy, ProxySetupError


WORKER_IMAGE = "nexus-browser-worker:1.0"

WORKER_LIMIT = threading.BoundedSemaphore(1)

ROOT = Path(__file__).resolve().parents[2]

CONTROLLED_TARGETS = {
    "https://example.com/",
    "https://example.org/"
}


class BrowserWorkerError(RuntimeError):
    pass


def run_browser_audit(url, *, controlled_test=False):

    url = normalize_url(url)

    # General live browser testing remains disabled.
    if url not in CONTROLLED_TARGETS:

        raise BrowserWorkerError(
            "General browser testing is not enabled."
        )

    if (
        not controlled_test
        and os.getenv("NEXUS_BROWSER_WORKER_READY") != "1"
    ):

        raise BrowserWorkerError(
            "Isolated browser worker is disabled."
        )

    seccomp = (
        ROOT / "scripts" /
        "website_browser_worker" / "seccomp.json"
    )

    if not seccomp.is_file():

        raise BrowserWorkerError(
            "Browser sandbox configuration unavailable."
        )

    if not WORKER_LIMIT.acquire(blocking=False):

        raise BrowserWorkerError(
            "Browser worker is currently busy."
        )

    name = "nexus-job-browser-" + uuid4().hex[:16]

    try:

        with job_proxy(url) as job:

            try:

                result = bounded_worker_run(
                    [
                        "docker", "run",
                        "--rm",
                        "--name", name,
                        "--label",
                        "nexus.browser-job=" + job["job_id"],
                        "-i",
                        "--network", job["network"],
                        "--dns", "127.0.0.1",
                        "--read-only",
                        "--user", "65532:65532",
                        "--memory", "768m",
                        "--cpus", "1",
                        "--pids-limit", "128",
                        "--shm-size", "256m",
                        "--tmpfs",
                        "/tmp:rw,nosuid,nodev,size=256m",
                        "--cap-drop", "ALL",
                        "--security-opt", "no-new-privileges",
                        "--security-opt", f"seccomp={seccomp}",
                        "--env", "HOME=/tmp",
                        "--env",
                        "NEXUS_BROWSER_WORKER_ENABLED=1",
                        "--env",
                        "NEXUS_BROWSER_EGRESS_PROXY="
                        + job["proxy_url"],
                        "--pull", "never",
                        WORKER_IMAGE
                    ],
                    input=json.dumps({"url": url}),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=100
                )

                if result.returncode != 0:

                    raise BrowserWorkerError(
                        "Browser execution failed. Exit code: "
                        + str(result.returncode)
                    )

                if len(result.stdout.encode("utf-8")) > 1024 * 1024:

                    raise BrowserWorkerError(
                        "Browser report size exceeded."
                    )

                audit = json.loads(result.stdout)

                if (
                    not isinstance(audit, dict)
                    or audit.get("mode") != "restricted_live_browser"
                    or not isinstance(audit.get("devices"), dict)
                    or set(audit["devices"]) != {
                        "desktop", "tablet", "mobile"
                    }
                    or not all(
                        isinstance(value, dict)
                        for value in audit["devices"].values()
                    )
                ):

                    raise BrowserWorkerError(
                        "Invalid browser report structure."
                    )

                return audit

            finally:

                try:

                    subprocess.run(
                        ["docker", "rm", "-f", name],
                        capture_output=True,
                        timeout=5
                    )

                except (
                    OSError,
                    subprocess.TimeoutExpired
                ):
                    pass

    except ProxySetupError:

        raise BrowserWorkerError(
            "Restricted proxy setup failed."
        ) from None

    except (
        subprocess.TimeoutExpired,
        OSError,
        ValueError
    ):

        raise BrowserWorkerError(
            "Browser worker unavailable or timed out."
        ) from None

    finally:

        WORKER_LIMIT.release()
