from pathlib import Path
from tempfile import mkdtemp
from uuid import uuid4
from shutil import rmtree
from io import BytesIO

from PIL import Image

from .browser_manager import BrowserManager
from .ui_tester import UITester


class ScreenshotTester:
    """Capture visual evidence from trusted offline HTML."""

    DEVICES = UITester.DEVICES

    MAX_SCREENSHOT_BYTES = 10 * 1024 * 1024

    def capture(self, html, devices=None):

        if devices is None:
            devices = list(self.DEVICES)

        if not devices:
            raise ValueError("Select at least one device.")

        devices = list(dict.fromkeys(devices))

        for device in devices:

            if device not in self.DEVICES:
                raise ValueError(
                    f"Unsupported device: {device}"
                )

        output_directory = Path(
            mkdtemp(prefix="nexus_website_screenshots_")
        )

        screenshots = []

        try:

            with BrowserManager() as browser:

                for device in devices:

                    viewport = self.DEVICES[device]

                    result = browser.test_html(
                        html,
                        width=viewport["width"],
                        height=viewport["height"],
                        capture_screenshot=True
                    )

                    png = result.pop("screenshot_png")

                    if len(png) > self.MAX_SCREENSHOT_BYTES:
                        raise ValueError(
                            "Screenshot size limit exceeded."
                        )

                    with Image.open(BytesIO(png)) as image:

                        if image.format != "PNG":
                            raise ValueError("Invalid screenshot format.")

                        width, height = image.size

                    screenshot_id = uuid4().hex

                    filename = (
                        f"{device}_{screenshot_id}.png"
                    )

                    path = output_directory / filename

                    path.write_bytes(png)

                    screenshots.append({
                        "id": screenshot_id,
                        "device": device,
                        "filename": filename,
                        "width": width,
                        "height": height,
                        "size_bytes": len(png),
                        "horizontal_overflow": result[
                            "layout"
                        ]["horizontal_overflow"],
                        "title": result["title"]
                    })

                browser_launches = browser.launch_count

            return {
                "status": "completed",
                "mode": "offline_test",
                "directory": str(output_directory),
                "screenshots": screenshots,
                "total_screenshots": len(screenshots),
                "browser_launches": browser_launches
            }

        except Exception:

            rmtree(
                output_directory,
                ignore_errors=True
            )

            raise
