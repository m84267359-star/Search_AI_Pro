import pytest

from backend.website_testing.ui_tester import UITester


def make_result(width=390, document_width=390):

    return {
        "layout": {
            "viewport_width": width,
            "document_width": document_width,
            "horizontal_overflow": (
                document_width > width
            )
        },
        "javascript_errors": [],
        "console_errors": [],
        "console_warnings": [],
        "failed_requests": []
    }


def test_normal_layout():

    tester = UITester()

    result = tester.analyze_result(
        "mobile",
        make_result()
    )

    assert result == []


def test_mobile_overflow():

    tester = UITester()

    result = tester.analyze_result(
        "mobile",
        make_result(390, 1140)
    )

    assert len(result) == 1

    assert result[0]["type"] == (
        "horizontal_overflow"
    )

    assert result[0]["evidence"][
        "overflow_pixels"
    ] == 750


def test_javascript_error():

    tester = UITester()

    data = make_result()
    data["javascript_errors"] = ["Test JS error"]

    result = tester.analyze_result(
        "desktop",
        data
    )

    assert result[0]["type"] == "javascript_error"


def test_console_error():

    tester = UITester()

    data = make_result()
    data["console_errors"] = ["Test console error"]

    result = tester.analyze_result(
        "desktop",
        data
    )

    assert result[0]["type"] == "console_error"


def test_console_warning():

    tester = UITester()

    data = make_result()
    data["console_warnings"] = ["Test warning"]

    result = tester.analyze_result(
        "tablet",
        data
    )

    assert result[0]["severity"] == "low"


def test_failed_resource():

    tester = UITester()

    data = make_result()

    data["failed_requests"] = [{
        "url": "https://example.com/image.png",
        "error": "Request blocked"
    }]

    result = tester.analyze_result(
        "mobile",
        data
    )

    assert result[0]["severity"] == "info"


def test_invalid_device():

    tester = UITester()

    with pytest.raises(ValueError):

        tester.test_responsive(
            "<h1>Test</h1>",
            devices=["unknown"]
        )


def test_empty_devices():

    tester = UITester()

    with pytest.raises(ValueError):

        tester.test_responsive(
            "<h1>Test</h1>",
            devices=[]
        )


def test_device_configuration():

    assert UITester.DEVICES["desktop"]["width"] == 1440

    assert UITester.DEVICES["tablet"]["width"] == 768

    assert UITester.DEVICES["mobile"]["width"] == 390


def test_responsive_browser_integration():

    tester = UITester()

    html = """
    <style>
        body { margin: 0; }
        div { width: 1100px; }
    </style>
    <div>Responsive Test</div>
    """

    result = tester.test_responsive(html)

    assert result["summary"]["devices_tested"] == 3

    assert result["summary"]["devices_passed"] == 1

    assert result["summary"]["devices_with_issues"] == 2

    assert result["browser_launches"] == 1
