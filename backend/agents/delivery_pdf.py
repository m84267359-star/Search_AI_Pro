from datetime import datetime
from services.pdf_export import generate_chat_pdf


def create_delivery_pdf(title, content):

    if not isinstance(content, str) or not content.strip():
        raise ValueError("PDF content is required")

    if len(content) > 100000:
        raise ValueError("PDF content is too long")

    messages = [
        {
            "role": "assistant",
            "content": content,
            "sources": "[]"
        }
    ]

    pdf = generate_chat_pdf(title, messages)

    if not isinstance(pdf, bytes) or not pdf.startswith(b"%PDF"):
        raise ValueError("PDF generation failed")

    if len(pdf) > 10 * 1024 * 1024:
        raise ValueError("PDF exceeds the 10 MB application limit")

    filename = (
        "Search_AI_Pro_"
        + datetime.now().strftime("%Y%m%d_%H%M%S")
        + ".pdf"
    )

    return filename, pdf
