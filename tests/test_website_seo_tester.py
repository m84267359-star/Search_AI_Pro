from backend.website_testing.seo_tester import SEOTester


def issue_types(result):

    return {
        issue["type"]
        for issue in result["issues"]
    }


def test_missing_title():

    result = SEOTester().analyze("<html></html>")

    assert "missing_title" in issue_types(result)


def test_valid_title():

    result = SEOTester().analyze(
        "<title>Agentic Nexus</title>"
    )

    assert "missing_title" not in issue_types(result)


def test_long_title():

    result = SEOTester().analyze(
        "<title>" + "A" * 100 + "</title>"
    )

    assert "long_title" in issue_types(result)


def test_missing_description():

    result = SEOTester().analyze("<html></html>")

    assert "missing_meta_description" in issue_types(result)


def test_missing_h1():

    result = SEOTester().analyze("<h2>Test</h2>")

    assert "missing_h1" in issue_types(result)


def test_multiple_h1():

    result = SEOTester().analyze(
        "<h1>First</h1><h1>Second</h1>"
    )

    assert "multiple_h1" in issue_types(result)


def test_heading_hierarchy():

    result = SEOTester().analyze(
        "<h1>Main</h1><h3>Section</h3>"
    )

    assert "heading_level_skipped" in issue_types(result)


def test_missing_image_alt():

    result = SEOTester().analyze(
        '<img src="logo.png">'
    )

    assert result["summary"]["images_missing_alt"] == 1


def test_decorative_image():

    result = SEOTester().analyze(
        '<img src="decoration.png" alt="">'
    )

    assert result["summary"]["images_missing_alt"] == 0


def test_missing_canonical():

    result = SEOTester().analyze("<html></html>")

    assert "missing_canonical" in issue_types(result)


def test_valid_canonical():

    result = SEOTester().analyze(
        '<link rel="canonical" href="https://example.com/">'
    )

    assert "invalid_canonical" not in issue_types(result)


def test_invalid_canonical():

    result = SEOTester().analyze(
        '<link rel="canonical" href="javascript:void(0)">'
    )

    assert "invalid_canonical" in issue_types(result)


def test_missing_viewport():

    result = SEOTester().analyze("<html></html>")

    assert "missing_viewport" in issue_types(result)


def test_missing_language():

    result = SEOTester().analyze("<html></html>")

    assert "missing_html_language" in issue_types(result)


def test_noindex():

    result = SEOTester().analyze(
        '<meta name="robots" content="noindex, follow">'
    )

    assert "noindex_detected" in issue_types(result)


def test_nofollow():

    result = SEOTester().analyze(
        '<meta name="robots" content="nofollow">'
    )

    assert "nofollow_detected" in issue_types(result)


def test_missing_charset():

    result = SEOTester().analyze("<html></html>")

    assert "missing_charset" in issue_types(result)


def test_complete_seo_html():

    html = """
    <html lang="en">

    <head>

        <meta charset="UTF-8">

        <title>Agentic Nexus</title>

        <meta name="description"
              content="AI Research and Automation Platform">

        <meta name="viewport"
              content="width=device-width, initial-scale=1">

        <link rel="canonical"
              href="https://example.com/">

        <meta property="og:title"
              content="Agentic Nexus">

        <meta property="og:description"
              content="AI Research Platform">

        <meta property="og:image"
              content="https://example.com/logo.png">

    </head>

    <body>

        <h1>Agentic Nexus</h1>

        <h2>Our Features</h2>

        <img src="logo.png" alt="Agentic Nexus Logo">

    </body>

    </html>
    """

    result = SEOTester().analyze(html)

    assert result["summary"]["total_findings"] == 0
