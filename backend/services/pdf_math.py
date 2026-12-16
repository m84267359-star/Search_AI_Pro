"""Offline math support for the chat PDF exporter."""
import base64
import re
import uuid
from pathlib import Path
from html import escape
from xml.etree.ElementTree import Element
from markdown.extensions import Extension
from markdown.inlinepatterns import InlineProcessor
from markdown.util import AtomicString

# Backticks are processed first by Python-Markdown. Escapes are processed later.
MATH = r"(?<!\\)(?:\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|\$(?![\s$])([^$\n]+?)(?<!\s)\$(?!\d))"

class PdfMathInline(InlineProcessor):
    def __init__(self, slots):
        super().__init__(MATH)
        self.slots = slots

    def handleMatch(self, match, data):
        index = next(i for i in range(1, 5) if match.group(i) is not None)
        formula = match.group(index)
        if len(formula) > 4000 or '\x02' in formula or '\x03' in formula:
            return None, None, None
        token = 'nx-pdf-math-' + uuid.uuid4().hex
        node = Element('span', {'class': token})
        node.text = AtomicString(match.group(0))
        self.slots.append((token, formula, index <= 2))
        return node, match.start(0), match.end(0)

class PdfMathExtension(Extension):
    def __init__(self, slots):
        super().__init__()
        self.slots = slots

    def extendMarkdown(self, md):
        md.inlinePatterns.register(PdfMathInline(self.slots), 'nx_pdf_math', 185)


def _embedded_css(vendor):
    root = vendor.resolve()
    css = (root / 'katex.min.css').read_text(encoding='utf-8')
    types = {'.woff2': 'font/woff2', '.woff': 'font/woff', '.ttf': 'font/ttf'}
    cache = {}
    def embed(match):
        name = match.group(1).strip().strip('\"\'')
        path = (root / name).resolve()
        if not path.is_relative_to(root) or path.suffix.lower() not in types:
            raise ValueError('Unexpected KaTeX font reference')
        if path not in cache:
            cache[path] = 'data:' + types[path.suffix.lower()] + ';base64,' + base64.b64encode(path.read_bytes()).decode('ascii')
        return 'url("' + cache[path] + '")'
    return re.sub(r'url\(([^)]+)\)', embed, css)


def render_pdf_math(browser, document, slots):
    if not slots:
        return document
    vendor = Path(__file__).resolve().parents[2] / 'frontend/static/vendor/katex'
    page = None
    try:
        css = _embedded_css(vendor)
        # This page never receives conversation HTML. Only the trusted local library runs.
        page = browser.new_page()
        page.route('**/*', lambda route: route.abort())
        page.set_content('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'">')
        page.add_script_tag(path=str(vendor / 'katex.min.js'))
        rendered = page.evaluate("""items => items.map(item => {
            try {
                return katex.renderToString(item[1], {
                    displayMode: item[2], throwOnError: true, trust: false,
                    maxExpand: 1000, maxSize: 20, output: 'htmlAndMathml'
                });
            } catch (_) { return null; }
        })""", [list(slot) for slot in slots])
        for (token, formula, display), result in zip(slots, rendered):
            if result is None:
                continue  # Keep the original escaped source on unsupported math.
            pattern = r'<span class="' + re.escape(token) + r'">[\s\S]*?</span>'
            wrapper = '<span class="nx-pdf-equation' + (' nx-pdf-display' if display else '') + '">' + result + '</span>'
            document = re.sub(pattern, lambda _: wrapper, document, count=1)
        document = document.replace("img-src data:", "img-src data:; font-src data:", 1)
        document = document.replace('</head>', '<style>' + css + '\n.nx-pdf-equation {overflow-wrap:normal;} .nx-pdf-display {display:block;break-inside:avoid;margin:8px 0;} .nx-pdf-display .katex-display {white-space:normal;} .katex {font-size:1em;line-height:1.2;} </style></head>', 1)
    except Exception as exc:
        print('PDF math rendering failed:', type(exc).__name__)
    finally:
        if page is not None:
            page.close()
    return document
