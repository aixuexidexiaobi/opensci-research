"""PDF text for the web edition. The browser renders the original bytes with PDF.js."""
import io
import re

from pypdf import PdfReader
from .references import DOI_RE, REF_HEAD_RE
from .scholarly import parse_doi


def clean_page(text):
    # Some manuscript PDFs place running margin numbers directly after each text line.
    lines = text.replace('\x00', '').splitlines()
    numbers = [re.search(r'(\d{1,4})$', line) for line in lines]
    start = 0
    for i in range(1, len(lines) + 1):
        if (i < len(lines) and numbers[i] and numbers[i-1]
                and int(numbers[i][1]) == int(numbers[i-1][1]) + 1):
            continue
        if i - start >= 5:
            for j in range(start, i):
                lines[j] = lines[j][:numbers[j].start()]
        start = i
    return '\n'.join(lines)


def read_pdf(raw, first_only=False):
    if b'%PDF-' not in raw[:1024]:
        raise ValueError('请选择有效的 PDF 文件。')
    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted and not reader.decrypt(''):
            raise ValueError('请先解除 PDF 密码保护。')
        if not first_only and len(reader.pages) > 350:
            raise ValueError('暂支持 350 页以内的 PDF。')
        meta = reader.metadata or {}
        title = str(meta.get('/Title') or '').strip()
        fragments = []

        def collect(text, cm, tm, font, size):
            if len(text.strip()) > 5 and not DOI_RE.search(text):
                fragments.append((round(abs(size * tm[3] * cm[3]), 1), text.strip()))

        first = reader.pages[0].extract_text(visitor_text=collect)
        header = REF_HEAD_RE.split(first, maxsplit=1)[0]
        if fragments and (not title or re.fullmatch(r'[\w.-]+_[\w.-]+', title)):
            size = max(n for n, _ in fragments)
            heading = ' '.join(t for n, t in fragments if n == size and n >= 12 and t in header)
            title = heading[:240] or title
        dois = dict.fromkeys(parse_doi(d) for d in DOI_RE.findall(header))
        pages = [first]
        if not first_only:
            for i in range(1, len(reader.pages)):
                pages.append(reader.pages[i].extract_text())
        return dict(title=' '.join(title.split())[:500], author=str(meta.get('/Author') or '')[:500],
                    dois=[d for d in dois if d][:5], pages=[clean_page(p) for p in pages])
    except Exception as e:
        if isinstance(e, ValueError) and str(e).startswith(('请先解除','暂支持')):
            raise
        raise ValueError('无法读取 PDF，请检查文档完整性及密码保护。') from None
