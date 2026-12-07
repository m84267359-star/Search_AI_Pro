import shutil
import subprocess
import tempfile

from pathlib import Path

root = Path(__file__).resolve().parents[2]

source = root / "backend" / "website_testing"
config = root / "scripts" / "website_fetch_worker"

with tempfile.TemporaryDirectory() as temp:

    context = Path(temp)
    package = context / "website_testing"
    package.mkdir()

    for name in (
        "url_validator.py",
        "network_guard.py",
        "secure_http_client.py",
        "html_fetcher.py",
        "link_checker.py",
        "link_probe_worker.py"
    ):
        shutil.copy2(source / name, package / name)

    (package / "__init__.py").write_text(
        "", encoding="utf-8"
    )

    for name in ("Dockerfile", "entrypoint.sh"):
        shutil.copy2(config / name, context / name)

    subprocess.run(
        [
            "docker", "build",
            "-t", "nexus-website-worker:1.0",
            str(context)
        ],
        check=True
    )

print("Website worker image built successfully")
