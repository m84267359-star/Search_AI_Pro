"""Plain-text/Markdown workflow report renderer; no external assets or HTML."""
import io
import re
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer


# NEXUS_REPORT_BRANDING_V1
from pathlib import Path
from PIL import Image
from reportlab.lib.utils import ImageReader


def _report_brand_images():
    folder = Path(__file__).resolve().parents[2] / 'frontend/static/images'
    with Image.open(folder / 'search-ai-logo.webp') as original:
        logo = original.convert('RGBA')
        logo.thumbnail((240, 240), Image.Resampling.LANCZOS)
    with Image.open(folder / 'nexus-watermark.webp') as original:
        watermark = original.convert('RGBA')
        watermark.thumbnail((850, 850), Image.Resampling.LANCZOS)
    # Preserve an existing translucent watermark; cap opaque artwork at 14%.
    alpha = watermark.getchannel('A')
    peak = alpha.getextrema()[1]
    if peak > 36:
        watermark.putalpha(alpha.point(lambda n: round(n * 36 / peak)))
    return ImageReader(logo), ImageReader(watermark)


def _draw_brand_image(canvas, image, x, y, width, height):
    iw, ih = image.getSize()
    scale = min(width / iw, height / ih)
    dw, dh = iw * scale, ih * scale
    canvas.drawImage(image, x + (width-dw)/2, y + (height-dh)/2,
                     width=dw, height=dh, mask='auto')


def render_report(title, content):
    logo, watermark = _report_brand_images()
    out = io.BytesIO()
    purple = colors.HexColor('#6342B5')
    ink = colors.HexColor('#253047')
    styles = {
        'title': ParagraphStyle('ReportTitle', fontName='Helvetica-Bold', fontSize=23, leading=29, textColor=ink, spaceAfter=20),
        'heading': ParagraphStyle('ReportHeading', fontName='Helvetica-Bold', fontSize=15, leading=19, textColor=purple, spaceBefore=12, spaceAfter=7, keepWithNext=True),
        'sub': ParagraphStyle('ReportSub', fontName='Helvetica-Bold', fontSize=12, leading=16, textColor=ink, spaceBefore=9, spaceAfter=5, keepWithNext=True),
        'body': ParagraphStyle('ReportBody', fontName='Helvetica', fontSize=11, leading=16, textColor=ink, spaceAfter=7, splitLongWords=True),
        'bullet': ParagraphStyle('ReportBullet', fontName='Helvetica', fontSize=11, leading=16, textColor=ink, leftIndent=16, firstLineIndent=-10, spaceAfter=5, splitLongWords=True),
    }
    def clean(s):
        return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', s)
    def inline(s):
        s = escape(clean(s))
        s = re.sub(r'\*\*([^*\n]+)\*\*', r'<b>\1</b>', s)
        return s
    story = [Paragraph(escape(clean(title)), styles['title'])]
    for line in content.splitlines():
        line = line.strip()
        if not line:
            story.append(Spacer(1, 4)); continue
        heading = re.match(r'^(#{1,6})\s+(.+)$', line)
        if heading:
            value = heading.group(2)
            if value.casefold() == title.casefold(): continue
            story.append(Paragraph(inline(value), styles['heading' if len(heading.group(1)) <= 2 else 'sub']))
        elif re.match(r'^[-*+]\s+', line):
            story.append(Paragraph('• ' + inline(re.sub(r'^[-*+]\s+', '', line)), styles['bullet']))
        elif re.fullmatch(r'[-*_]{3,}', line):
            story.append(Spacer(1, 5))
        else:
            story.append(Paragraph(inline(line), styles['body']))
    def page(canvas, doc):
        w, h = A4
        canvas.saveState()
        _draw_brand_image(canvas, watermark, (w-350)/2, (h-350)/2, 350, 350)
        _draw_brand_image(canvas, logo, w-100, h-66, 52, 52)
        canvas.restoreState()
        canvas.setTitle(title)
        canvas.setAuthor('Agentic Nexus')
        canvas.setFillColor(purple)
        canvas.setFont('Helvetica-Bold', 12)
        canvas.drawString(48, h-34, 'Agentic Nexus')
        canvas.setFont('Helvetica', 9)
        canvas.setFillColor(colors.HexColor('#667085'))
        canvas.drawString(48, h-49, 'Workflow report')
        canvas.setStrokeColor(colors.HexColor('#D9D2EC'))
        canvas.line(48, h-76, w-48, h-76)
        canvas.line(48, 42, w-48, 42)
        canvas.drawString(48, 28, 'Agentic Nexus | Generated report')
        canvas.drawRightString(w-48, 28, 'Page %s' % doc.page)
    SimpleDocTemplate(out, pagesize=A4, leftMargin=48, rightMargin=48, topMargin=92, bottomMargin=58).build(story, onFirstPage=page, onLaterPages=page)
    return out.getvalue()
