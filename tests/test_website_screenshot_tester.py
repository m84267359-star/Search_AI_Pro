from pathlib import Path
from shutil import rmtree

import pytest

from PIL import Image

from backend.website_testing.screenshot_tester import ScreenshotTester


def test_invalid_device():

    with pytest.raises(ValueError):

        ScreenshotTester().capture(
            "<h1>Test</h1>",
            devices=["unknown"]
        )


def test_empty_devices():

    with pytest.raises(ValueError):

        ScreenshotTester().capture(
            "<h1>Test</h1>",
            devices=[]
        )


def test_device_sizes():

    assert ScreenshotTester.DEVICES["desktop"]["width"] == 1440

    assert ScreenshotTester.DEVICES["tablet"]["width"] == 768

    assert ScreenshotTester.DEVICES["mobile"]["width"] == 390


def test_screenshot_capture():

    html = """
    <style>
        body { margin: 0; }
        div { width: 1100px; }
    </style>
    <div>Screenshot testing</div>
    """

    result = ScreenshotTester().capture(html)

    directory = Path(result["directory"])

    try:

        assert result["total_screenshots"] == 3

        assert result["browser_launches"] == 1

        for screenshot in result["screenshots"]:

            path = directory / screenshot["filename"]

            assert path.exists()

            assert path.stat().st_size > 0

            with Image.open(path) as image:

                assert image.format == "PNG"

                expected = ScreenshotTester.DEVICES[
                    screenshot["device"]
                ]

                assert image.size == (
                    expected["width"],
                    expected["height"]
                )

        devices = {
            item["device"]: item
            for item in result["screenshots"]
        }

        assert devices["desktop"]["horizontal_overflow"] is False

        assert devices["tablet"]["horizontal_overflow"] is True

        assert devices["mobile"]["horizontal_overflow"] is True

    finally:

        rmtree(directory, ignore_errors=True)
