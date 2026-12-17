"""Minimal HTML -> DOCX conversion used to save edits made to a mammoth-rendered
preview. Supports headings, paragraphs, bold/italic, bullet/numbered lists,
inline images (as mammoth embeds them, base64 data URIs) and simple tables -
the same subset mammoth produces from a plain Word document. Anything fancier
in the original file (custom styles, nested tables, complex layout) is not
round-tripped.
"""
import base64
import io
from html.parser import HTMLParser

from docx import Document
from docx.shared import Inches

HEADING_STYLES = {'h1': 'Heading 1', 'h2': 'Heading 2', 'h3': 'Heading 3', 'h4': 'Heading 4'}
_VOID_TAGS = {'br', 'img', 'hr', 'meta', 'link', 'input'}


class _Node:
    __slots__ = ('tag', 'attrs', 'children')

    def __init__(self, tag, attrs=None):
        self.tag = tag
        self.attrs = dict(attrs or [])
        self.children = []


class _TreeBuilder(HTMLParser):
    """Builds a simple nested-node tree so block-level tags (tables, lists) can be
    walked recursively, instead of tracking state in a flat stream of events."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node('root')
        self._stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, attrs)
        self._stack[-1].children.append(node)
        if tag not in _VOID_TAGS:
            self._stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._stack[-1].children.append(_Node(tag, attrs))

    def handle_endtag(self, tag):
        for i in range(len(self._stack) - 1, 0, -1):
            if self._stack[i].tag == tag:
                del self._stack[i:]
                return

    def handle_data(self, data):
        if data:
            self._stack[-1].children.append(data)


def _add_image(paragraph, src):
    if not src or not src.startswith('data:'):
        return
    try:
        _header, b64data = src.split(',', 1)
        raw = base64.b64decode(b64data)
    except Exception:
        return
    try:
        run = paragraph.add_run()
        run.add_picture(io.BytesIO(raw), width=Inches(5.5))
    except Exception:
        pass


def _emit_inline(children, paragraph, bold=False, italic=False):
    for child in children:
        if isinstance(child, str):
            if child:
                run = paragraph.add_run(child)
                run.bold = bold
                run.italic = italic
            continue
        tag = child.tag
        if tag in ('strong', 'b'):
            _emit_inline(child.children, paragraph, bold=True, italic=italic)
        elif tag in ('em', 'i'):
            _emit_inline(child.children, paragraph, bold=bold, italic=True)
        elif tag == 'br':
            paragraph.add_run().add_break()
        elif tag == 'img':
            _add_image(paragraph, child.attrs.get('src', ''))
        else:
            _emit_inline(child.children, paragraph, bold=bold, italic=italic)


def _emit_table(document, node):
    rows = [r for r in node.children if not isinstance(r, str) and r.tag == 'tr']
    if not rows:
        return
    ncols = max(
        (len([c for c in r.children if not isinstance(c, str) and c.tag in ('td', 'th')]) for r in rows),
        default=0,
    )
    if ncols == 0:
        return
    table = document.add_table(rows=0, cols=ncols)
    try:
        table.style = 'Table Grid'
    except Exception:
        pass
    for r in rows:
        cells = [c for c in r.children if not isinstance(c, str) and c.tag in ('td', 'th')]
        row = table.add_row()
        for i, cell_node in enumerate(cells):
            if i >= ncols:
                break
            _emit_inline(cell_node.children, row.cells[i].paragraphs[0])


def _emit_block(document, node):
    tag = node.tag
    if tag in ('ul', 'ol'):
        list_style = 'List Bullet' if tag == 'ul' else 'List Number'
        for child in node.children:
            if isinstance(child, str) or child.tag != 'li':
                continue
            _emit_inline(child.children, document.add_paragraph(style=list_style))
        return
    if tag == 'table':
        _emit_table(document, node)
        return
    if tag in HEADING_STYLES:
        _emit_inline(node.children, document.add_paragraph(style=HEADING_STYLES[tag]))
        return
    if tag == 'img':
        _add_image(document.add_paragraph(), node.attrs.get('src', ''))
        return
    # p, div, or any other block-ish wrapper: treat as a plain paragraph.
    _emit_inline(node.children, document.add_paragraph())


def html_to_docx_bytes(html):
    """Convert a simple HTML fragment (as produced by mammoth) into a .docx file's bytes."""
    builder = _TreeBuilder()
    builder.feed(html or '')
    document = Document()
    for node in builder.root.children:
        if isinstance(node, str):
            if node.strip():
                document.add_paragraph(node)
            continue
        _emit_block(document, node)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()
