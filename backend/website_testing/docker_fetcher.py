import json
import os
import subprocess
import threading

from uuid import uuid4
from .html_fetcher import normalize_url, HTMLFetchError


WORKER_IMAGE = "nexus-website-worker:1.0"

WORKER_LIMIT = threading.BoundedSemaphore(2)

WORKER_ARGS = [
    "--rm",
    "-i",
    "--network", "bridge",
    "--dns", "1.1.1.1",
    "--read-only",
    "--tmpfs", "/run:rw,nosuid,nodev,noexec,size=8m",
    "--memory", "128m",
    "--cpus", "0.5",
    "--pids-limit", "32",
    "--cap-drop", "ALL",
    "--cap-add", "NET_ADMIN",
    "--cap-add", "SETUID",
    "--cap-add", "SETGID",
    "--cap-add", "SETPCAP",
    "--security-opt", "no-new-privileges",
    "--pull", "never"
]


def cleanup_worker(name):

    try:
        subprocess.run(
            ["docker", "rm", "-f", name],
            capture_output=True,
            timeout=10,
            check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def fetch_html(url, *, check_links=False):

    if os.getenv("NEXUS_WEBSITE_FETCH_MODE") != "docker":
        raise HTMLFetchError("Website worker is not enabled.")

    try:
        url = normalize_url(url)
    except ValueError:
        raise HTMLFetchError("Invalid HTTPS website URL.") from None

    if not WORKER_LIMIT.acquire(blocking=False):
        raise HTMLFetchError(
            "Website testing is busy. Please try again."
        )

    name = "nexus-website-" + uuid4().hex
    completed = False

    try:

        result = subprocess.run(
            [
                "docker", "run",
                "--name", name,
                *WORKER_ARGS,
                WORKER_IMAGE,
                *(
                    ["-m", "website_testing.link_probe_worker"]
                    if check_links else []
                )
            ],
            input=json.dumps({"url": url}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=50 if check_links else 35,
            check=False
        )

        if result.returncode != 0:
            raise HTMLFetchError(
                "Website unavailable or blocked by network policy."
            )

        completed = True

        data = json.loads(result.stdout)

        # DOCKER_LINK_TESTING_V1

        observations = None

        if check_links:

            if not isinstance(data, dict):
                raise HTMLFetchError("Invalid link testing response.")

            observations = data.get("observations")
            data = data.get("page")

            if (
                not isinstance(observations, list)
                or len(observations) > 6
            ):
                raise HTMLFetchError("Invalid link evidence.")

        if not isinstance(data, dict):
            raise HTMLFetchError("Invalid website worker response.")

        if (
            data.get("status_code") != 200
            or not isinstance(data.get("html"), str)
            or not isinstance(data.get("headers"), dict)
            or len(data["html"].encode("utf-8")) > 1024 * 1024
        ):
            raise HTMLFetchError("Invalid website response.")

        if check_links:
            data["link_observations"] = observations

        return data

    except subprocess.TimeoutExpired:
        raise HTMLFetchError(
            "Website fetching timed out."
        ) from None

    except OSError:
        raise HTMLFetchError(
            "Docker website worker is unavailable."
        ) from None

    except (json.JSONDecodeError, UnicodeError):
        raise HTMLFetchError(
            "Unable to read website worker response."
        ) from None

    finally:
        try:
            if not completed:
                cleanup_worker(name)
        finally:
            WORKER_LIMIT.release()
