# SEO_EVIDENCE_V1
from .finding_evidence import build_evidence

from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup


class SEOTester:
    """Analyze HTML for basic SEO findings."""

    def analyze(self, html, base_url=None):

        soup = BeautifulSoup(html, "html.parser")

        issues = []

        def add_issue(
            issue_type,
            severity,
            message,
            recommendation
        ):
            issues.append({
                "type": issue_type,
                "severity": severity,
                "message": message,
                "recommendation": recommendation
            })

        # Page title

        title_tag = soup.find("title")

        title = (
            title_tag.get_text(strip=True)
            if title_tag else ""
        )

        if not title:
            add_issue(
                "missing_title",
                "medium",
                "Page title is missing or empty.",
                "Add a descriptive page title."
            )

        elif len(title) > 70:
            add_issue(
                "long_title",
                "low",
                "Page title may be too long.",
                "Use a concise and descriptive title."
            )

        # Meta description

        description_tag = soup.find(
            "meta",
            attrs={"name": "description"}
        )

        description = (
            description_tag.get("content", "").strip()
            if description_tag else ""
        )

        if not description:
            add_issue(
                "missing_meta_description",
                "low",
                "Meta description is missing.",
                "Add a relevant page description."
            )

        elif len(description) > 160:
            add_issue(
                "long_meta_description",
                "low",
                "Meta description may be too long.",
                "Use a concise page description."
            )

        # Heading structure

        headings = soup.find_all([
            "h1", "h2", "h3",
            "h4", "h5", "h6"
        ])

        h1_tags = soup.find_all("h1")

        if not h1_tags:
            add_issue(
                "missing_h1",
                "medium",
                "No H1 heading was found.",
                "Add a clear main page heading."
            )

        elif len(h1_tags) > 1:
            add_issue(
                "multiple_h1",
                "info",
                "Multiple H1 headings were found.",
                "Review whether the heading structure is clear."
            )

        previous_level = 0

        for heading in headings:

            level = int(heading.name[1])

            if previous_level and level > previous_level + 1:

                add_issue(
                    "heading_level_skipped",
                    "low",
                    f"Heading jumps from H{previous_level} to H{level}.",
                    "Maintain a logical heading hierarchy."
                )

            previous_level = level

        # Image alternative text

        images = soup.find_all("img")

        missing_alt = [
            image for image in images
            if not image.has_attr("alt")
        ]

        if missing_alt:
            add_issue(
                "missing_image_alt",
                "medium",
                f"{len(missing_alt)} images have no ALT attribute.",
                "Add meaningful ALT text or empty ALT for decorative images."
            )

        # Canonical URL

        canonical = soup.find(
            "link",
            rel="canonical"
        )

        canonical_url = (
            canonical.get("href", "").strip()
            if canonical else ""
        )

        if not canonical_url:
            add_issue(
                "missing_canonical",
                "info",
                "Canonical URL was not found.",
                "Consider adding a canonical URL where appropriate."
            )

        else:

            try:
                resolved = urljoin(
                    base_url or "",
                    canonical_url
                )

                parsed = urlsplit(resolved)

                if (
                    parsed.scheme not in ("http", "https")
                    or not parsed.hostname
                ):
                    raise ValueError("Invalid canonical")

            except ValueError:

                add_issue(
                    "invalid_canonical",
                    "medium",
                    "Canonical URL may be invalid.",
                    "Review the canonical URL configuration."
                )

        # Mobile viewport

        viewport = soup.find(
            "meta",
            attrs={"name": "viewport"}
        )

        if not viewport or not viewport.get("content", "").strip():
            add_issue(
                "missing_viewport",
                "medium",
                "Mobile viewport configuration is missing.",
                "Add a suitable viewport meta tag."
            )

        # HTML language

        html_tag = soup.find("html")

        language = (
            html_tag.get("lang", "").strip()
            if html_tag else ""
        )

        if not language:
            add_issue(
                "missing_html_language",
                "low",
                "HTML language is not declared.",
                "Add a language attribute to the HTML element."
            )

        # Character encoding

        charset = soup.find("meta", charset=True)

        if not charset:
            add_issue(
                "missing_charset",
                "info",
                "No HTML charset declaration was found.",
                "Verify character encoding in HTML or HTTP headers."
            )

        # Search engine indexing

        robots_tag = soup.find(
            "meta",
            attrs={"name": "robots"}
        )

        robots = (
            robots_tag.get("content", "").lower()
            if robots_tag else ""
        )

        directives = {
            item.strip()
            for item in robots.split(",")
        }

        if "noindex" in directives or "none" in directives:
            add_issue(
                "noindex_detected",
                "info",
                "Page contains a noindex directive.",
                "Confirm whether the page should appear in search results."
            )

        if "nofollow" in directives or "none" in directives:
            add_issue(
                "nofollow_detected",
                "info",
                "Page contains a nofollow directive.",
                "Confirm whether this directive is intentional."
            )

        # Open Graph metadata

        og_title = soup.find(
            "meta",
            property="og:title"
        )

        og_description = soup.find(
            "meta",
            property="og:description"
        )

        og_image = soup.find(
            "meta",
            property="og:image"
        )

        og_metadata = {
            "title": bool(
                og_title and og_title.get("content", "").strip()
            ),
            "description": bool(
                og_description and og_description.get("content", "").strip()
            ),
            "image": bool(
                og_image and og_image.get("content", "").strip()
            )
        }

        if not all(og_metadata.values()):

            add_issue(
                "incomplete_open_graph",
                "info",
                "Open Graph metadata is incomplete.",
                "Consider adding social sharing metadata."
            )

        # Attach evidence from elements already inspected.

        for issue in issues:

            kind = issue.get("type")

            if kind == "missing_image_alt":

                issue["affected_count"] = len(missing_alt)

                issue["affected_elements"] = [
                    build_evidence(element)
                    for element in missing_alt[:20]
                ]

            elif kind == "long_title":

                issue.update(
                    build_evidence(soup.find("title"))
                )

            elif kind == "long_meta_description":

                issue.update(build_evidence(
                    soup.find("meta", attrs={"name": "description"})
                ))

            elif kind == "multiple_h1":

                issue["affected_count"] = len(h1_tags)

                issue["affected_elements"] = [
                    build_evidence(element)
                    for element in h1_tags[:20]
                ]

            elif kind in ("noindex_detected", "nofollow_detected"):

                issue.update(build_evidence(robots_tag))

            elif kind == "missing_h1":

                issue["location_note"] = (
                    "Page-level finding: no H1 element found."
                )

            elif kind == "missing_canonical":

                issue["location_note"] = (
                    "Page metadata: canonical link not detected."
                )

        summary = {
            "title": title,
            "title_length": len(title),
            "description": description,
            "description_length": len(description),
            "h1_count": len(h1_tags),
            "heading_count": len(headings),
            "total_images": len(images),
            "images_missing_alt": len(missing_alt),
            "canonical_url": canonical_url,
            "language": language,
            "robots": robots,
            "open_graph": og_metadata,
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
            "issues": issues
        }
