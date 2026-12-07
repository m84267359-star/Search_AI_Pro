from backend.website_testing.performance_tester import PerformanceTester


def test_normal_performance():

    result = PerformanceTester().analyze_metrics({
        "page_load_ms": 1000,
        "dom_content_loaded_ms": 500,
        "resources": []
    })

    assert result["summary"]["total_findings"] == 0


def test_slow_page():

    result = PerformanceTester().analyze_metrics({
        "page_load_ms": 4500
    })

    assert result["issues"][0]["type"] == "slow_page_load"


def test_slow_dom():

    result = PerformanceTester().analyze_metrics({
        "dom_content_loaded_ms": 2800
    })

    assert result["issues"][0]["type"] == "slow_dom_loading"


def test_slow_resource():

    result = PerformanceTester().analyze_metrics({
        "resources": [{
            "name": "app.js",
            "duration_ms": 1800,
            "transfer_size": 50000
        }]
    })

    assert result["summary"]["slow_resources"] == 1

    assert result["issues"][0]["type"] == "slow_resource"


def test_large_resource():

    result = PerformanceTester().analyze_metrics({
        "resources": [{
            "name": "banner.png",
            "duration_ms": 500,
            "transfer_size": 2500000
        }]
    })

    assert result["issues"][0]["type"] == "large_resource"


def test_large_total_transfer():

    result = PerformanceTester().analyze_metrics({
        "resources": [{
            "name": "large-image.png",
            "transfer_size": 6000000
        }]
    })

    assert any(
        issue["type"] == "large_page_transfer"
        for issue in result["issues"]
    )


def test_unknown_resource_size():

    result = PerformanceTester().analyze_metrics({
        "resources": [{
            "name": "external.js",
            "transfer_size": 0
        }]
    })

    assert result["summary"][
        "unknown_or_zero_resource_sizes"
    ] == 1


def test_missing_metrics():

    result = PerformanceTester().analyze_metrics({})

    assert result["summary"]["total_findings"] == 0

    assert result["summary"]["page_load_ms"] is None


def test_invalid_metrics():

    result = PerformanceTester().analyze_metrics({
        "page_load_ms": -100,
        "dom_content_loaded_ms": "unknown"
    })

    assert result["summary"]["total_findings"] == 0


def test_resource_count():

    result = PerformanceTester().analyze_metrics({
        "resources": [
            {"name": "app.js"},
            {"name": "style.css"},
            {"name": "logo.png"}
        ]
    })

    assert result["summary"]["resource_count"] == 3
