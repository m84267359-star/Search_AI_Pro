# WEBSITE_PDF_FORMAT_V2

from io import BytesIO

from xml.sax.saxutils import escape





class WebsiteReportGenerator:



    MAX_FINDINGS = 500

    MAX_PDF_BYTES = 8 * 1024 * 1024



    @staticmethod

    def clean(value, limit=2000):



        text = str(value if value is not None else "Unavailable")



        return "".join(

            char for char in text

            if char.isprintable() or char == "\n"

        )[:limit]



    def generate(self, report):



        import base64



        from reportlab.lib import colors

        from reportlab.lib.pagesizes import A4

        from reportlab.lib.styles import getSampleStyleSheet

        from reportlab.platypus import (

            SimpleDocTemplate,

            Paragraph,

            Spacer,

            Table,

            TableStyle,

            Image,

            PageBreak,

            KeepTogether

        )



        from .screenshot_report import validate_image, DEVICES



        # WEBSITE_PDF_LOGO_V1



        from pathlib import Path

        from reportlab.lib.utils import ImageReader



        logo_path = (

            Path(__file__).resolve().parents[2]

            / "frontend"

            / "static"

            / "images"

            / "search-ai-logo.png"

        )



        project_logo = None



        if logo_path.is_file():

            try:

                project_logo = ImageReader(str(logo_path))

                logo_width, logo_height = project_logo.getSize()

            except Exception:

                project_logo = None



        buffer = BytesIO()



        navy = colors.HexColor("#172033")

        purple = colors.HexColor("#7357CF")

        light = colors.HexColor("#F1F3F8")

        muted = colors.HexColor("#64748B")



        styles = getSampleStyleSheet()



        styles["Title"].textColor = navy

        styles["Title"].fontSize = 23

        styles["Title"].leading = 28



        styles["Heading1"].textColor = purple

        styles["Heading1"].fontSize = 16

        styles["Heading1"].spaceBefore = 16

        styles["Heading1"].spaceAfter = 10



        styles["Heading2"].textColor = navy

        styles["Heading2"].fontSize = 12



        styles["BodyText"].fontSize = 10

        styles["BodyText"].leading = 13

        styles["BodyText"].spaceAfter = 3

        styles["BodyText"].splitLongWords = 1



        doc = SimpleDocTemplate(

            buffer,

            pagesize=A4,

            rightMargin=45,

            leftMargin=45,

            topMargin=65,

            bottomMargin=50,

            title="Agentic Nexus - Website Testing Report",

            author="Agentic Nexus"

        )



        story = []



        def paragraph(value, style="BodyText"):



            text = escape(self.clean(value))



            return Paragraph(

                text.replace("\n", "<br/>"),

                styles[style]

            )



        def add(value, style="BodyText"):



            story.append(paragraph(value, style))



        def heading(value):



            add(value, "Heading1")



        def field(label, value):



            add(f"{label}: {self.clean(value)}")



        def table(rows, widths):



            data = [

                [paragraph(cell) for cell in row]

                for row in rows

            ]



            result = Table(

                data,

                colWidths=widths,

                repeatRows=1,

                hAlign="LEFT"

            )



            result.setStyle(TableStyle([

                ("BACKGROUND", (0, 0), (-1, 0), light),

                ("ROWBACKGROUNDS", (0, 1), (-1, -1),

                    [colors.white, light]),

                ("VALIGN", (0, 0), (-1, -1), "TOP"),

                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),

                ("TOPPADDING", (0, 0), (-1, -1), 6),

                ("LINEBELOW", (0, 0), (-1, 0), 1, purple)

            ]))



            story.append(result)

            story.append(Spacer(1, 12))



        # NEXUS_PDF_BACKGROUND_V2
        from pathlib import Path as _WatermarkPath
        from PIL import Image as _WatermarkImage
        from reportlab.lib.utils import ImageReader as _WatermarkReader

        _wm_path = (_WatermarkPath(__file__).resolve().parents[2]
                    / "frontend" / "static" / "images" / "search-ai-logo.png")
        with _WatermarkImage.open(_wm_path) as _source_logo:
            _wm_image = _source_logo.convert("RGBA")
        _wm_image.thumbnail((1200, 1200))
        _wm_image.putalpha(_wm_image.getchannel("A").point(lambda a: round(a * 0.12)))
        _wm_logo = _WatermarkReader(_wm_image)
        _wm_width, _wm_height = _wm_image.size

        def footer(canvas, document):



            canvas.saveState()



            width, height = A4

            # Draw before the header and report contents.
            _wm_scale = min(width * 0.75 / _wm_width,
                            height * 0.70 / _wm_height)
            _wm_w, _wm_h = _wm_width * _wm_scale, _wm_height * _wm_scale
            canvas.drawImage(_wm_logo, (width - _wm_w) / 2,
                             (height - _wm_h) / 2,
                             width=_wm_w, height=_wm_h, mask="auto")




            canvas.setFillColor(navy)

            canvas.rect(

                0, height - 40,

                width, 40,

                fill=1, stroke=0

            )



            canvas.setFillColor(colors.white)

            canvas.setFont("Helvetica-Bold", 11)



            brand_x = 45



            if project_logo is not None:



                scale = min(

                    80 / logo_width,

                    30 / logo_height

                )



                w = logo_width * scale

                h = logo_height * scale



                canvas.drawImage(

                    project_logo,

                    45,

                    height - 20 - h / 2,

                    width=w,

                    height=h,

                    mask="auto"

                )



                brand_x += w + 10



            if project_logo is None:

                canvas.drawString(

                    45,

                    height - 24,

                    "AGENTIC NEXUS"

                )



            canvas.setFont("Helvetica", 9)



            canvas.drawRightString(

                width - 45,

                height - 25,

                "Website Testing Agent"

            )



            canvas.setStrokeColor(light)

            canvas.line(45, 38, width - 45, 38)



            canvas.setFillColor(muted)

            canvas.setFont("Helvetica", 9)



            canvas.drawString(

                45, 25,

                "Private testing report"

            )



            canvas.drawRightString(

                width - 45, 25,

                f"Page {document.page}"

            )



            canvas.restoreState()



        # REPORT OVERVIEW



        add("Website Testing Report", "Title")



        field("Website", report.get("website_url"))

        field("Report ID", report.get("report_id"))

        field("Created at", report.get("created_at"))

        field("Testing mode", report.get("mode"))

        field("Status", report.get("status"))

        elapsed = report.get("execution_time_ms")



        field(

            "Execution time",

            f"{elapsed / 1000:.2f} seconds"

            if type(elapsed) in (int, float)

            else "Unavailable"

        )



        summary = report.get("summary", {})



        heading("Executive Summary")



        table([

            ["Severity", "Findings"],

            ["Total findings", summary.get("total_findings", 0)],

            ["High", summary.get("high", 0)],

            ["Medium", summary.get("medium", 0)],

            ["Low", summary.get("low", 0)],

            ["Informational", summary.get("info", 0)]

        ], [300, 200])



        add(

            "Findings are observations from the available "

            "testing modules. They may overlap and do not "

            "represent a complete website or security audit."

        )



        # TESTING COVERAGE



        heading("Testing Coverage")



        modules = report.get("modules", {})



        coverage = [["Module", "Status"]]



        for name, module in modules.items():



            coverage.append([

                name.replace("_", " ").title(),

                module.get("status", "not_tested")

            ])



        table(coverage, [300, 200])



        for name, module in modules.items():



            note = module.get("note") or module.get("reason")



            if note:



                field(

                    name.replace("_", " ").title(),

                    note

                )



        # DETECTED FINDINGS



        # PDF_FINDING_EVIDENCE_V1



        groups = report.get("finding_groups", [])



        if groups:



            heading("Grouped Findings Summary")



            rows = [

                ["Finding", "Module", "Severity", "Count"]

            ]



            for group in groups[:100]:



                rows.append([

                    str(group.get("type", "")).replace("_", " ").title(),

                    group.get("module"),

                    group.get("severity"),

                    group.get("count")

                ])



            table(rows, [210, 125, 85, 80])



            add(

                "Counts represent recorded observations. "

                "Different modules may report overlapping issues."

            )



        heading("Detected Findings")



        findings = report.get("findings", [])



        if not findings:

            add("No findings recorded by the executed checks.")



        for index, issue in enumerate(

            findings[:self.MAX_FINDINGS],

            start=1

        ):



            block_start = len(story)



            title = issue.get(

                "type", "Website finding"

            ).replace("_", " ").title()



            add(f"Finding {index}: {title}", "Heading2")



            field("Module", issue.get("module"))

            field("Severity", issue.get("severity"))



            if issue.get("device"):

                field("Device", issue["device"])



            if issue.get("url"):

                field("Resource", issue["url"])



            if issue.get("selector"):



                field("Element location", issue["selector"])



            if issue.get("source_line"):



                field("HTML source line", issue["source_line"])



            if issue.get("html_evidence"):



                field("Sanitized HTML evidence", issue["html_evidence"])



            if issue.get("location_note"):



                add(issue["location_note"])



            if issue.get("affected_count") is not None:



                field("Affected elements", issue["affected_count"])



            for evidence in issue.get("affected_elements", [])[:5]:



                if evidence.get("selector"):

                    field("Element", evidence["selector"])



                if evidence.get("html_evidence"):

                    field("Evidence", evidence["html_evidence"])



            if len(issue.get("affected_elements", [])) > 5:



                add("PDF displays the first five stored element examples.")



            field("Description", issue.get("message"))



            field(

                "Suggested fix",

                issue.get("recommendation")

            )



            story.append(Spacer(1, 6))



            story[block_start:] = [

                KeepTogether(story[block_start:])

            ]



        if len(findings) > self.MAX_FINDINGS:



            add(

                f"PDF includes {self.MAX_FINDINGS} of "

                f"{len(findings)} recorded findings."

            )



        # LINK VERIFICATION



        heading("Internal Link Verification")



        links = modules.get("links", {})

        # PDF_LINK_COVERAGE_V2



        coverage = links.get("coverage", {})



        if coverage:



            table([

                ["Link coverage", "Count"],

                ["Anchor links scanned", coverage.get("discovered", 0)],

                ["Eligible URLs", coverage.get("eligible", 0)],

                ["Excluded anchors", coverage.get("excluded", 0)],

                ["Selected for testing", coverage.get("selected", 0)],

                ["Attempted", coverage.get("attempted", 0)],

                ["Unchecked eligible URLs",

                    coverage.get("unchecked_eligible",

                                 coverage.get("eligible", 0))]

            ], [300, 200])



            reasons = coverage.get("exclusion_reasons", {})



            if reasons:



                add("Link Exclusion Reasons", "Heading2")



                rows = [["Reason", "Count"]]



                for reason, count in reasons.items():



                    rows.append([

                        reason.replace("_", " ").title(),

                        count

                    ])



                table(rows, [300, 200])



            if coverage.get("scan_truncated"):



                add("Only the first 500 anchor links were scanned.")



        checked = links.get("checked_links", [])



        if checked:



            rows = [

                ["URL", "HTTP", "Method", "Result"]

            ]



            for item in checked[:6]:



                rows.append([

                    item.get("url", ""),

                    item.get("status_code"),

                    item.get("method"),

                    item.get("result")

                ])



            table(rows, [245, 65, 65, 125])



        else:



            add(

                "No live internal link verification "

                "results available."

            )



        # PERFORMANCE



        heading("Website Performance")



        performance = modules.get("performance", {})



        metrics = performance.get("metrics", {})



        if metrics:



            rows = [["Metric", "Value"]]



            for name, value in metrics.items():



                if type(value) in (int, float):



                    rows.append([

                        name.replace("_", " ").title(),

                        value

                    ])



            table(rows, [300, 200])



        else:

            add("HTTP performance metrics unavailable.")



        for device, values in performance.get(

            "browser_metrics", {}

        ).items():



            add(device.title(), "Heading2")



            for name, value in values.items():



                field(

                    name.replace("_", " ").title(),

                    value

                )



        if performance.get("note"):

            add(performance["note"])



        # RESPONSIVE UI



        heading("Responsive UI Analysis")



        responsive = modules.get("responsive_ui", {})

        devices = responsive.get("devices", {})



        if not devices:

            add("Live responsive testing not available.")



        for device, data in devices.items():



            add(device.title(), "Heading2")



            viewport = data.get("viewport", {})

            layout = data.get("layout", {})



            field(

                "Viewport",

                f"{viewport.get('width', '?')} x "

                f"{viewport.get('height', '?')}"

            )



            field(

                "Horizontal overflow",

                layout.get("horizontal_overflow")

            )



            field(

                "JavaScript errors",

                len(data.get("javascript_errors", []))

            )



            field(

                "Console errors",

                len(data.get("console_errors", []))

            )



            field(

                "Network errors",

                len(data.get("network_errors", []))

            )



            field(

                "Blocked requests",

                data.get("blocked_requests")

            )



            if data.get("navigation_error"):

                add(data["navigation_error"])



        # WEBSITE SCREENSHOTS



        heading("Website Screenshots")



        screenshots = modules.get(

            "screenshots", {}

        ).get("screenshots", {})



        captured = 0



        for device in DEVICES:



            screenshot = screenshots.get(device)



            if not isinstance(screenshot, dict):

                continue



            validated = validate_image(

                {

                    **screenshot,

                    "status": "captured"

                },

                device

            )



            if validated is None:

                continue



            raw = base64.b64decode(

                validated["image_base64"],

                validate=True

            )



            width = validated["width"]

            height = validated["height"]



            scale = min(

                480 / width,

                520 / height,

                1

            )



            story.append(PageBreak())



            add(

                f"{device.title()} Screenshot",

                "Heading1"

            )



            field("Resolution", f"{width} x {height}")



            story.append(Image(

                BytesIO(raw),

                width=width * scale,

                height=height * scale

            ))



            captured += 1



        if not captured:

            add("No validated screenshots available.")



        # AI RECOMMENDATIONS



        heading("Gemini AI Recommendations")



        analysis = report.get("ai_analysis", {})



        field(

            "AI analysis status",

            analysis.get("status", "not_available")

        )



        for item in analysis.get(

            "recommendations", []

        )[:12]:



            block_start = len(story)



            add(

                f"{item.get('finding_id', '')} - "

                f"{item.get('type', 'Finding')}",

                "Heading2"

            )



            field(

                "Explanation",

                item.get("explanation")

            )



            field(

                "Possible impact",

                item.get("possible_impact")

            )



            field(

                "Suggested fix",

                item.get("suggested_fix")

            )



            story.append(Spacer(1, 6))



            story[block_start:] = [

                KeepTogether(story[block_start:])

            ]



        if analysis.get("status") == "completed":



            field(

                "Findings analyzed by AI",

                f"{len(analysis.get('recommendations', []))} "

                f"of {len(findings)}"

            )



        if analysis.get("note"):

            add(analysis["note"])



        heading("Report Limitations")



        add(

            "Results apply to the tested page and available "

            "observations. Restricted network requests may "

            "affect browser behavior. AI suggestions require "

            "manual review. This report does not certify "

            "website security or accessibility compliance."

        )



        doc.build(

            story,

            onFirstPage=footer,

            onLaterPages=footer

        )



        pdf = buffer.getvalue()



        if len(pdf) > self.MAX_PDF_BYTES:

            raise ValueError("PDF size limit exceeded.")



        return pdf

