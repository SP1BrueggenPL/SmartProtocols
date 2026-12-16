"""Minimal HTML -> DOCX conversion used to save edits made to a mammoth-rendered
preview. Supports headings, paragraphs, bold/italic and bullet/numbered lists -
the same subset mammoth produces from a plain Word document. Anything fancier
in the original file (images, tables, custom styles) is not round-tripped.
"""
import io
from html.parser import HTMLParser

from docx import Document


class _HTMLToDocx(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.document = document
        self.paragraph = None
        self.bold = 0
        self.italic = 0
        self.list_style = None

    def _ensure_paragraph(self, style=None):
        self.paragraph = self.document.add_paragraph(style=style)

    def handle_starttag(self, tag, attrs):
        if tag in ('p', 'div'):
            self._ensure_paragraph()
        elif tag in ('h1', 'h2', 'h3', 'h4'):
            self._ensure_paragraph(style=f'Heading {tag[1]}')
        elif tag in ('ul', 'ol'):
            self.list_style = 'List Bullet' if tag == 'ul' else 'List Number'
        elif tag == 'li':
            self._ensure_paragraph(style=self.list_style or 'List Bullet')
        elif tag in ('strong', 'b'):
            self.bold += 1
        elif tag in ('em', 'i'):
            self.italic += 1
        elif tag == 'br' and self.paragraph is not None:
            self.paragraph.add_run().add_break()

    def handle_endtag(self, tag):
        if tag in ('strong', 'b'):
            self.bold = max(0, self.bold - 1)
        elif tag in ('em', 'i'):
            self.italic = max(0, self.italic - 1)
        elif tag in ('ul', 'ol'):
            self.list_style = None
        elif tag in ('p', 'div', 'li', 'h1', 'h2', 'h3', 'h4'):
            self.paragraph = None

    def handle_data(self, data):
        if not data:
            return
        if self.paragraph is None:
            if not data.strip():
                return
            self._ensure_paragraph()
        run = self.paragraph.add_run(data)
        run.bold = bool(self.bold)
        run.italic = bool(self.italic)


def html_to_docx_bytes(html):
    """Convert a simple HTML fragment (as produced by mammoth) into a .docx file's bytes."""
    document = Document()
    parser = _HTMLToDocx(document)
    parser.feed(html or '')
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()
