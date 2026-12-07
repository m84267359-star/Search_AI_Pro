import pytest

from backend.website_testing.accessibility_tester import AccessibilityTester


def issue_types(html):

    result = AccessibilityTester().analyze(html)

    return {
        issue["type"]
        for issue in result["issues"]
    }


@pytest.mark.parametrize("html, expected", [

    (
        '<img src="logo.png">',
        "missing_image_alt"
    ),
    (
        '<input type="email">',
        "missing_form_label"
    ),
    (
        '<button></button>',
        "unnamed_button"
    ),
    (
        '<a href="/about"></a>',
        "unnamed_link"
    ),
    (
        '<iframe src="/video"></iframe>',
        "missing_iframe_title"
    ),
    (
        '<html></html>',
        "missing_language"
    ),
    (
        '<h1>Main</h1><h3>Section</h3>',
        "heading_level_skipped"
    ),
    (
        '<button tabindex="5">Submit</button>',
        "positive_tabindex"
    ),
    (
        '<div>Content</div>',
        "missing_main_landmark"
    ),
    (
        '<div id="a"></div><div id="a"></div>',
        "duplicate_id"
    )

])
def test_accessibility_issues(html, expected):

    assert expected in issue_types(html)


@pytest.mark.parametrize("html, unexpected", [

    (
        '<img src="logo.png" alt="Company Logo">',
        "missing_image_alt"
    ),
    (
        '<img src="decoration.png" alt="">',
        "missing_image_alt"
    ),
    (
        '<label for="email">Email</label>'
        '<input id="email">',
        "missing_form_label"
    ),
    (
        '<label>Email<input type="email"></label>',
        "missing_form_label"
    ),
    (
        '<input aria-label="Email">',
        "missing_form_label"
    ),
    (
        '<input type="hidden">',
        "missing_form_label"
    ),
    (
        '<button aria-label="Close"></button>',
        "unnamed_button"
    ),
    (
        '<button>Submit</button>',
        "unnamed_button"
    ),
    (
        '<a href="/home"><img alt="Home"></a>',
        "unnamed_link"
    ),
    (
        '<iframe title="Demo video"></iframe>',
        "missing_iframe_title"
    ),
    (
        '<button tabindex="0">Submit</button>',
        "positive_tabindex"
    ),
    (
        '<main>Page Content</main>',
        "missing_main_landmark"
    ),
    (
        '<img hidden src="logo.png">',
        "missing_image_alt"
    )

])
def test_valid_accessibility(html, unexpected):

    assert unexpected not in issue_types(html)


def test_complete_accessible_html():

    html = """
    <html lang="en">

    <head>
        <title>Agentic Nexus</title>
    </head>

    <body>

        <main>

            <h1>Agentic Nexus</h1>

            <h2>Contact Us</h2>

            <img src="logo.png" alt="Company Logo">

            <label for="email">Email</label>

            <input id="email" type="email">

            <button>Submit</button>

            <a href="/home">Home</a>

            <iframe title="Demo video"></iframe>

        </main>

    </body>

    </html>
    """

    result = AccessibilityTester().analyze(html)

    assert result["summary"]["total_findings"] == 0

    assert result["compliance_verified"] is False
