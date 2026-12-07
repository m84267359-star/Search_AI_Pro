import base64


class LiveScreenshotCapture:

    MAX_IMAGE_BYTES = 120 * 1024

    @classmethod
    def capture(cls, page, viewport):

        try:

            for quality in (75, 55, 35):

                image = page.screenshot(
                    type="jpeg",
                    quality=quality,
                    full_page=False,
                    animations="disabled",
                    caret="hide",
                    scale="css",
                    timeout=5000
                )

                if len(image) <= cls.MAX_IMAGE_BYTES:

                    return {
                        "status": "captured",
                        "format": "jpeg",
                        "width": viewport["width"],
                        "height": viewport["height"],
                        "size_bytes": len(image),
                        "image_base64": base64.b64encode(
                            image
                        ).decode("ascii")
                    }

            return {
                "status": "skipped",
                "reason": "Screenshot size limit exceeded."
            }

        except Exception:

            return {
                "status": "failed",
                "reason": "Unable to capture screenshot."
            }
