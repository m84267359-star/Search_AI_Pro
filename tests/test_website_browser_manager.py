from backend.website_testing.browser_manager import BrowserManager

import pytest

# REUSABLE_BROWSER_FIXTURE_V1

@pytest.fixture(scope="module")
def manager():
    with BrowserManager() as browser:
        yield browser




def test_browser_page_title(manager):

    result = manager.test_html(
        "<html><head><title>Nexus Test</title></head></html>"
    )

    assert result["status"] == "completed"
    assert result["title"] == "Nexus Test"
    assert result["mode"] == "offline_test"


def test_console_error_detection(manager):

    result = manager.test_html(
        "<script>console.error('Test error')</script>"
    )

    assert "Test error" in result["console_errors"]


def test_console_warning_detection(manager):

    result = manager.test_html(
        "<script>console.warn('Test warning')</script>"
    )

    assert "Test warning" in result["console_warnings"]


def test_javascript_error_detection(manager):

    result = manager.test_html(
        "<script>throw new Error('Test bug')</script>"
    )

    assert any(
        "Test bug" in error
        for error in result["javascript_errors"]
    )


def test_horizontal_overflow(manager):

    result = manager.test_html(
        '<div style="width:1800px">Test</div>',
        width=390,
        height=844
    )

    assert result["layout"]["horizontal_overflow"] is True


def test_normal_responsive_layout(manager):

    result = manager.test_html(
        '<div style="width:100%">Test</div>',
        width=390,
        height=844
    )

    assert result["layout"]["horizontal_overflow"] is False


def test_page_loading_time(manager):

    result = manager.test_html("<h1>Nexus</h1>")

    assert result["load_time_ms"] >= 0
