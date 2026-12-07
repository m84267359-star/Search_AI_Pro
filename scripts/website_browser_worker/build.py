from pathlib import Path
import shutil
import subprocess
import tempfile
import json


ROOT = Path(__file__).resolve().parents[2]

SOURCE = ROOT / "backend" / "website_testing"

CONFIG = ROOT / "scripts" / "website_browser_worker"

IMAGE = "nexus-browser-worker:1.0"

FILES = (
    "url_validator.py",
    "network_guard.py",
    "secure_http_client.py",
    "html_fetcher.py",
    "live_browser_audit.py",
    "live_screenshot.py",
    "browser_worker.py"
)


def main():

    profile = json.loads(
        (CONFIG / "seccomp.json").read_text(
            encoding="utf-8-sig"
        )
    )

    if profile.get("defaultAction") != "SCMP_ACT_ERRNO":
        raise ValueError("Unexpected seccomp profile.")

    with tempfile.TemporaryDirectory(
        prefix="nexus_browser_build_"
    ) as directory:

        context = Path(directory)

        package = context / "website_testing"

        package.mkdir()

        (package / "__init__.py").write_text(
            "",
            encoding="utf-8"
        )

        for filename in FILES:

            source = SOURCE / filename

            if not source.is_file():
                raise FileNotFoundError(filename)

            shutil.copy2(
                source,
                package / filename
            )

        shutil.copy2(
            CONFIG / "Dockerfile",
            context / "Dockerfile"
        )

        subprocess.run(
            [
                "docker",
                "build",
                "-t", IMAGE,
                str(context)
            ],
            check=True
        )

    print("SUCCESS: Browser worker image built")


if __name__ == "__main__":
    main()
