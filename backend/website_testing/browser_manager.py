from time import perf_counter
from threading import get_ident

from playwright.sync_api import sync_playwright


class BrowserManager:
    """Reusable browser manager for offline website testing."""

    def __init__(self, timeout=15000):
        self.timeout = timeout
        self._playwright = None
        self._browser = None
        self._owner_thread = None
        self.launch_time_ms = 0
        self.launch_count = 0

    def _check_thread(self):
        if (
            self._owner_thread is not None
            and self._owner_thread != get_ident()
        ):
            raise RuntimeError(
                "BrowserManager cannot be shared across threads."
            )

    def start(self):
        self._check_thread()

        if self._browser is not None:
            if self._browser.is_connected():
                return self

            self.close()

        start = perf_counter()
        self._owner_thread = get_ident()

        try:
            self._playwright = sync_playwright().start()

            self._browser = self._playwright.chromium.launch(
                headless=True,
                timeout=self.timeout
            )

            self.launch_count += 1

            self.launch_time_ms = round(
                (perf_counter() - start) * 1000,
                2
            )

        except Exception:
            self.close()
            raise

        return self

    def close(self):
        self._check_thread()

        browser = self._browser
        playwright = self._playwright

        self._browser = None
        self._playwright = None

        try:
            if browser is not None:
                browser.close()

        finally:
            try:
                if playwright is not None:
                    playwright.stop()

            finally:
                self._owner_thread = None

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def test_html(self, html, width=1440, height=900, capture_screenshot=False):
        self._check_thread()

        start = perf_counter()
        temporary_browser = self._browser is None

        try:
            self.start()

            result = self._test_page(
                html,
                width,
                height,
                capture_screenshot
            )

            result["browser_launch_time_ms"] = (
                self.launch_time_ms
            )

        finally:
            if temporary_browser:
                self.close()

        result["total_time_ms"] = round(
            (perf_counter() - start) * 1000,
            2
        )

        return result

    def _test_page(self, html, width, height, capture_screenshot=False):
        console_errors = []
        console_warnings = []
        javascript_errors = []
        failed_requests = []
        http_errors = []

        context = self._browser.new_context(
            viewport={
                "width": width,
                "height": height
            },
            offline=True,
            service_workers="block",
            accept_downloads=False
        )

        try:
            context.route(
                "**/*",
                lambda route: route.abort()
            )

            context.route_web_socket(
                "**/*",
                lambda websocket: websocket.close()
            )

            page = context.new_page()

            page.set_default_timeout(self.timeout)
            page.set_default_navigation_timeout(
                self.timeout
            )

            def handle_console(message):
                if message.type == "error":
                    console_errors.append(
                        message.text[:2000]
                    )

                elif message.type == "warning":
                    console_warnings.append(
                        message.text[:2000]
                    )

            def handle_failed_request(request):
                failed_requests.append({
                    "url": request.url,
                    "method": request.method,
                    "error": request.failure
                })

            def handle_response(response):
                if response.status >= 400:
                    http_errors.append({
                        "url": response.url,
                        "status": response.status
                    })

            page.on("console", handle_console)

            page.on(
                "pageerror",
                lambda error: javascript_errors.append(
                    str(error)[:2000]
                )
            )

            page.on(
                "requestfailed",
                handle_failed_request
            )

            page.on("response", handle_response)

            load_start = perf_counter()

            page.set_content(
                html,
                wait_until="load",
                timeout=self.timeout
            )

            load_time = round(
                (perf_counter() - load_start) * 1000,
                2
            )

            layout = page.evaluate("""
                () => ({
                    viewport_width: window.innerWidth,
                    viewport_height: window.innerHeight,
                    document_width:
                        document.documentElement.scrollWidth,
                    document_height:
                        document.documentElement.scrollHeight,
                    horizontal_overflow:
                        document.documentElement.scrollWidth
                        > window.innerWidth
                })
            """)

            return {
                "status": "completed",
                "mode": "offline_test",
                "title": page.title(),
                "load_time_ms": load_time,
                "layout": layout,
                "console_errors": console_errors,
                "console_warnings": console_warnings,
                "javascript_errors": javascript_errors,
                "failed_requests": failed_requests,
                "http_errors": http_errors,
                **({
                    "screenshot_png": page.screenshot(
                        type="png",
                        full_page=False,
                        animations="disabled",
                        scale="css",
                        timeout=self.timeout
                    )
                } if capture_screenshot else {})
            }

        finally:
            context.close()
