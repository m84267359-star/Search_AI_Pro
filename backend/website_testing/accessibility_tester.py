# ACCESSIBILITY_EVIDENCE_V1
from .finding_evidence import build_evidence

from collections import Counter

from bs4 import BeautifulSoup


class AccessibilityTester:
    """Perform basic static HTML accessibility checks."""

    @staticmethod
    def is_hidden(element):

        for tag in [element, *element.parents]:

            if tag.has_attr("hidden"):
                return True

            if tag.get("aria-hidden", "").lower() == "true":
                return True

        return False

    @staticmethod
    def has_name(element, soup):

        if element.get("aria-label", "").strip():
            return True

        references = element.get(
            "aria-labelledby", ""
        ).split()

        for reference in references:

            label = soup.find(id=reference)

            if label and label.get_text(strip=True):
                return True

        if element.get("title", "").strip():
            return True

        return False

    def has_label(self, element, soup):

        if self.has_name(element, soup):
            return True

        element_id = element.get("id")

        if element_id:

            for label in soup.find_all(
                "label",
                attrs={"for": element_id}
            ):

                if label.get_text(strip=True):
                    return True

        parent_label = element.find_parent("label")

        if parent_label and parent_label.get_text(strip=True):
            return True

        return False

    def has_content_name(self, element, soup):

        if self.has_name(element, soup):
            return True

        if element.get_text(strip=True):
            return True

        for image in element.find_all("img"):

            if image.get("alt", "").strip():
                return True

        return False

    def analyze(self, html):

        soup = BeautifulSoup(html, "html.parser")

        issues = []

        def add_issue(
            issue_type,
            severity,
            message,
            recommendation,
            element=None
        ):

            issues.append({
                **build_evidence(element),
                "type": issue_type,
                "severity": severity,
                "message": message,
                "recommendation": recommendation,
                "element": (
                    element.name if element else None
                ),
                "element_id": (
                    element.get("id") if element else None
                )
            })

        # Image alternative text

        images = soup.find_all("img")

        for image in images:

            if self.is_hidden(image):
                continue

            if not image.has_attr("alt"):

                add_issue(
                    "missing_image_alt",
                    "medium",
                    "Image has no ALT attribute.",
                    "Provide meaningful ALT text or empty ALT for decorative images.",
                    image
                )

        # Form input labels

        controls = soup.find_all([
            "input", "textarea", "select"
        ])

        for control in controls:

            input_type = control.get(
                "type", "text"
            ).lower()

            if self.is_hidden(control):
                continue

            if input_type == "hidden":
                continue

            if control.name == "input":

                if input_type in ("submit", "reset"):
                    continue

                if input_type == "button":

                    if (
                        control.get("value", "").strip()
                        or self.has_name(control, soup)
                    ):
                        continue

                if input_type == "image":

                    if (
                        control.get("alt", "").strip()
                        or self.has_name(control, soup)
                    ):
                        continue

            if not self.has_label(control, soup):

                add_issue(
                    "missing_form_label",
                    "medium",
                    "Form control may have no accessible label.",
                    "Associate a label with the form control.",
                    control
                )

        # Button names

        buttons = soup.find_all("button")

        for button in buttons:

            if self.is_hidden(button):
                continue

            if not self.has_content_name(button, soup):

                add_issue(
                    "unnamed_button",
                    "medium",
                    "Button may have no accessible name.",
                    "Add visible button text or an aria-label.",
                    button
                )

        # Link names

        links = soup.find_all("a", href=True)

        for link in links:

            if self.is_hidden(link):
                continue

            if not self.has_content_name(link, soup):

                add_issue(
                    "unnamed_link",
                    "medium",
                    "Link may have no accessible name.",
                    "Provide meaningful link text or an accessible name.",
                    link
                )

        # Iframe titles

        frames = soup.find_all("iframe")

        for frame in frames:

            if self.is_hidden(frame):
                continue

            if not frame.get("title", "").strip():

                add_issue(
                    "missing_iframe_title",
                    "medium",
                    "Iframe has no descriptive title.",
                    "Add a title describing the iframe content.",
                    frame
                )

        # HTML language

        html_tag = soup.find("html")

        if not html_tag or not html_tag.get("lang", "").strip():

            add_issue(
                "missing_language",
                "medium",
                "Page language is not declared.",
                "Add the correct lang attribute to the HTML element."
            )

        # Heading hierarchy

        previous = 0

        for heading in soup.find_all([
            "h1", "h2", "h3", "h4", "h5", "h6"
        ]):

            if self.is_hidden(heading):
                continue

            level = int(heading.name[1])

            if previous and level > previous + 1:

                add_issue(
                    "heading_level_skipped",
                    "low",
                    f"Heading jumps from H{previous} to H{level}.",
                    "Review the heading hierarchy.",
                    heading
                )

            previous = level

        # Keyboard focus order

        for element in soup.find_all(tabindex=True):

            if self.is_hidden(element):
                continue

            try:

                tabindex = int(element["tabindex"])

                if tabindex > 0:

                    add_issue(
                        "positive_tabindex",
                        "low",
                        "Positive tabindex may affect keyboard navigation.",
                        "Prefer natural DOM focus order.",
                        element
                    )

            except ValueError:
                continue

        # Main landmark

        if not soup.find("main") and not soup.find(
            attrs={"role": "main"}
        ):

            add_issue(
                "missing_main_landmark",
                "low",
                "Main content landmark was not found.",
                "Consider using a main element."
            )

        # Duplicate IDs

        ids = Counter(
            element["id"]
            for element in soup.find_all(id=True)
            if element["id"]
        )

        for element_id, count in ids.items():

            if count > 1:

                add_issue(
                    "duplicate_id",
                    "low",
                    f"Element ID '{element_id}' appears {count} times.",
                    "Use unique IDs for HTML elements."
                )

        summary = {
            "images_checked": len(images),
            "form_controls_found": len(controls),
            "buttons_found": len(buttons),
            "links_found": len(links),
            "iframes_found": len(frames),
            "total_findings": len(issues),
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0
        }

        for issue in issues:
            summary[issue["severity"]] += 1

        return {
            "status": "completed",
            "mode": "static_html_analysis",
            "summary": summary,
            "issues": issues,
            "compliance_verified": False
        }
