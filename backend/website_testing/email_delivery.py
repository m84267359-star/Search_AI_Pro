import re

from database.website_testing_migration import report_session
from .report_generator import WebsiteReportGenerator


def get_owned_report(user_id, report_id):

    if (
        not isinstance(report_id, str)
        or not re.fullmatch(r"[a-f0-9]{32}", report_id)
    ):
        raise ValueError("Invalid website report ID.")

    with report_session(read_only=True) as db:

        report = db.get_report(
            int(user_id),
            report_id
        )

    if report is None:
        raise ValueError("Website report not found.")

    return report


def create_website_attachment(report):

    generator = WebsiteReportGenerator()

    pdf = generator.generate(report)

    if (
        not isinstance(pdf, bytes)
        or not pdf.startswith(b"%PDF")
    ):
        raise ValueError("Invalid PDF report.")

    if len(pdf) > 8 * 1024 * 1024:
        raise ValueError("PDF size limit exceeded.")

    filename = (
        "Agentic_Nexus_Website_Report_"
        + report["report_id"][:12]
        + ".pdf"
    )

    return filename, pdf
