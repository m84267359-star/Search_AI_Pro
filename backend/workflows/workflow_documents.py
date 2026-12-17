"""Generate bounded workflow documents and store them under their owning run."""
import csv
import io
import json
import re
from uuid import uuid4

from workflows.data_mapper import map_parameters, normalize_input

MAX_BYTES = 10 * 1024 * 1024
USER_QUOTA = 100 * 1024 * 1024
FORMATS = {
    "pdf": "application/pdf",
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def init_document_schema(conn):
    from database.database_backend import execute
    execute(conn, """
        CREATE TABLE IF NOT EXISTS visual_workflow_documents (
            id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL REFERENCES visual_workflow_runs(id) ON DELETE CASCADE,
            filename TEXT NOT NULL,
            format TEXT NOT NULL CHECK(format IN ('pdf', 'csv', 'xlsx')),
            size_bytes INTEGER NOT NULL CHECK(size_bytes > 0 AND size_bytes <= 10485760),
            content BYTEA NOT NULL
        )
    """)
    execute(conn, """
        CREATE INDEX IF NOT EXISTS idx_visual_documents_run
        ON visual_workflow_documents(run_id)
    """)


def validate_document(config):
    if config.get("format", "pdf") not in FORMATS:
        raise ValueError("Choose PDF, CSV or Excel.")
    if config.get("content_source", "previous") not in ("previous", "all"):
        raise ValueError("Invalid document content source.")
    title = config.get("title", "")
    if not isinstance(title, str) or len(title) > 120:
        raise ValueError("Invalid document title.")


def as_text(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2)


def cell_value(value):
    if value is None:
        return ""
    if type(value) in (bool, int, float):
        # Avoid loss of precision in Excel for long integer identifiers.
        if type(value) is int and abs(value) >= 10**15:
            return str(value)
        return value
    text = as_text(value)
    if len(text) > 32000:
        raise ValueError("A document cell exceeds 32000 characters.")
    return text


def table_data(value):
    items = value if isinstance(value, list) else [value]
    if len(items) > 2000:
        raise ValueError("Maximum 2000 document rows.")
    records = [item if isinstance(item, dict) else {"value": item} for item in items]
    headers = list(dict.fromkeys(key for record in records for key in record)) or ["value"]
    if len(headers) > 80:
        raise ValueError("Maximum 80 document columns.")
    return headers, [[cell_value(record.get(key)) for key in headers] for record in records]


def csv_safe(value):
    if isinstance(value, str) and (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))):
        return "'" + value
    return value


def generate_document(config, previous, results):
    validate_document(config)
    kind = config.get("format", "pdf")
    title = map_parameters(config.get("title") or "Agentic Nexus Report", previous)
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
        raise ValueError("Resolved document title must contain 1-120 characters.")
    title = title.strip()
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", title).strip("_-")[:80] or "Agentic_Nexus_Report"
    filename = "Agentic_Nexus_" + stem + "." + kind
    if config.get("content_source", "previous") == "all":
        data = [{"node": step["label"], "output": normalize_input(step["output"])}
                for step in results if step["status"] == "completed"]
    else:
        data = normalize_input(previous)
    if len(as_text(data).encode("utf-8")) > 262144:
        raise ValueError("Document input exceeds 256 KiB.")
    if kind == "pdf":
        # Use the existing branded renderer, with untrusted input as plain text.
        # No executable diagram markup or remote assets are accepted here.
        from workflows.report_renderer import render_report
        content = as_text(data)
        if not content.strip() or len(content) > 100000:
            raise ValueError("PDF content must contain 1-100000 characters.")
        if title == "Agentic Nexus Report":
            heading = re.match(r"^\s*#{1,6}\s+([^\n]+)", content)
            if heading:
                title = heading.group(1).strip()[:120] or title
        stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", title).strip("_-")[:80] or "Report"
        stem = re.sub(r"^(?:Agentic_Nexus_)+", "", stem, flags=re.I) or "Report"
        filename = "Agentic_Nexus_" + stem + ".pdf"
        blob = render_report(title, content)
        if not isinstance(blob, bytes) or not blob.startswith(b"%PDF"):
            raise RuntimeError("PDF generation failed.")
    else:
        headers, rows = table_data(data)
        if kind == "csv":
            stream = io.StringIO(newline="")
            writer = csv.writer(stream)
            writer.writerow([csv_safe(cell_value(h)) for h in headers])
            writer.writerows([csv_safe(v) for v in row] for row in rows)
            blob = stream.getvalue().encode("utf-8-sig")
        else:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill
            from openpyxl.utils import get_column_letter
            book = Workbook()
            sheet = book.active
            sheet.title = "Workflow Data"
            for r, values in enumerate([headers, *rows], 1):
                for c, value in enumerate(values, 1):
                    value = cell_value(value)
                    if isinstance(value, str):
                        value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)
                    cell = sheet.cell(r, c, value)
                    if isinstance(value, str):
                        cell.data_type = "s"  # Never execute data as a spreadsheet formula.
                    if r == 1:
                        cell.font = Font(bold=True, color="FFFFFF")
                        cell.fill = PatternFill("solid", fgColor="27324C")
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for c, h in enumerate(headers, 1):
                sheet.column_dimensions[get_column_letter(c)].width = min(40, max(14, len(str(h)) + 3))
            stream = io.BytesIO()
            book.save(stream)
            book.close()
            blob = stream.getvalue()
    if not 0 < len(blob) <= MAX_BYTES:
        raise ValueError("Generated file exceeds 10 MiB or is empty.")
    document = {"id": uuid4().hex, "filename": filename, "format": kind, "size_bytes": len(blob)}
    return document, blob


def store_document(conn, uid, run_id, document, blob):
    from database.database_backend import execute, fetch_one
    usage = fetch_one(conn, """
        SELECT COALESCE(SUM(d.size_bytes), 0) AS total
        FROM visual_workflow_documents d
        JOIN visual_workflow_runs r ON r.id=d.run_id
        JOIN visual_workflows w ON w.id=r.workflow_id
        WHERE w.user_id=:uid
    """, {"uid": uid})
    if usage["total"] + len(blob) > USER_QUOTA:
        raise ValueError("Document storage quota reached; delete old workflows to free space.")
    execute(conn, """
        INSERT INTO visual_workflow_documents(id, run_id, filename, format, size_bytes, content)
        VALUES(:id, :run_id, :filename, :format, :size_bytes, :content)
    """, {**document, "run_id": run_id, "content": blob})


if __name__ == "__main__":
    from pathlib import Path
    from dotenv import load_dotenv
    load_dotenv(Path.cwd()/".env", override=False)
    from database.database_backend import database_session, selected_engine
    print("Selected database engine:", selected_engine())
    with database_session(write_lock=True) as conn:
        init_document_schema(conn)
    print("SUCCESS: Workflow document table and index are ready.")
