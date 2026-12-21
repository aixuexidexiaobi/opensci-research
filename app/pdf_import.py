from pathlib import Path
import pymupdf as fitz
from .db import add_paper, initialize
from .references import extract_dois, extract_reference_candidates


def import_pdf(filename):
    initialize()
    path = Path(filename).expanduser().resolve()
    if not path.is_file() or path.suffix.lower() != '.pdf':
        raise ValueError('请选择有效的 PDF 文件。')
    with fitz.open(path) as doc:
        if doc.is_encrypted:
            raise ValueError('该 PDF 已加密，请先解除密码保护后再导入。')
        pages = [page.get_text('text') for page in doc]
        metadata = doc.metadata or {}
        page_count = len(doc)
    text = '\n\n'.join(f'===== 第 {i} 页 =====\n{content}' for i, content in enumerate(pages, 1))
    title = (metadata.get('title') or path.stem).strip()
    dois = extract_dois(text)
    meta = {'title': title, 'authors': metadata.get('author','') or '',
            'year': '', 'doi': dois[0] if dois else '', 'path': str(path),
            'abstract': '', 'full_text': text}
    refs = extract_reference_candidates(pages)
    paper_id, inserted = add_paper(meta, pages=pages, references=refs)
    return title, page_count, len(text), len(refs), meta['doi'], inserted
