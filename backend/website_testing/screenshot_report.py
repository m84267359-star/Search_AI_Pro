import base64
import binascii

from io import BytesIO
from PIL import Image


DEVICES = {
    "desktop": (1440, 900),
    "tablet": (768, 1024),
    "mobile": (390, 844)
}

MAX_IMAGE_BYTES = 120 * 1024


def validate_image(data, device):

    if not isinstance(data, dict):
        return None

    if data.get("status") != "captured":
        return None

    if data.get("format") != "jpeg":
        return None

    encoded = data.get("image_base64")

    if (
        not isinstance(encoded, str)
        or len(encoded) > 4 * ((MAX_IMAGE_BYTES + 2) // 3)
    ):
        return None

    try:

        raw = base64.b64decode(
            encoded,
            validate=True
        )

        if not raw or len(raw) > MAX_IMAGE_BYTES:
            return None

        with Image.open(BytesIO(raw)) as image:

            if image.format != "JPEG":
                return None

            if image.size != DEVICES[device]:
                return None

            image.verify()

        return {
            "device": device,
            "format": "jpeg",
            "width": DEVICES[device][0],
            "height": DEVICES[device][1],
            "size_bytes": len(raw),
            "image_base64": encoded
        }

    except (ValueError, OSError, binascii.Error):
        return None


def attach_screenshot_results(report, audit):

    screenshots = {}

    for device in DEVICES:

        data = audit.get("devices", {}).get(
            device, {}
        ).get("screenshot")

        validated = validate_image(
            data,
            device
        )

        if validated:
            screenshots[device] = validated

    count = len(screenshots)

    report["modules"]["screenshots"] = {
        "status": (
            "completed" if count == 3
            else "partial" if count
            else "not_tested"
        ),
        "mode": "live_viewport_screenshots",
        "captured_count": count,
        "screenshots": screenshots,
        "issues": [],
        "note": (
            f"{count} of 3 viewport screenshots captured. "
            "Third-party resources may be blocked."
        )
    }

    return report
