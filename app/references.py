"""从本地 PDF 文本中提取 DOI 与参考文献候选项；结果需要人工核验。"""
import re
from dataclasses import dataclass
from typing import Iterable

DOI_RE = re.compile(r'(?i)\b10\.\d{4,9}/[-._;()/:A-Z0-9]+')
REF_HEAD_RE = re.compile(
    r'(?im)^\s*(references|bibliography|参考文献|文献列表)\s*$'
)

@dataclass
class ReferenceCandidate:
    raw_text: str
    doi: str = ''


def normalize_doi(value: str) -> str:
    value = value.strip().rstrip('.,;:')
    value = re.sub(r'[)\]}]+$', '', value)
    return value.lower()


def extract_dois(text: str) -> list[str]:
    found = []
    seen = set()
    for match in DOI_RE.findall(text or ''):
        doi = normalize_doi(match)
        if doi and doi not in seen:
            seen.add(doi)
            found.append(doi)
    return found


def extract_reference_candidates(page_texts: Iterable[str], max_items: int = 300) -> list[ReferenceCandidate]:
    """只从 References/参考文献标题之后提取候选条目，不把普通正文误报为参考文献。"""
    text = '\n'.join(page_texts or [])
    match = REF_HEAD_RE.search(text)
    if not match:
        return []
    section = text[match.end():]
    # 清理常见页眉页脚和空行，再按编号/作者条目边界切分。
    lines = [re.sub(r'\s+', ' ', x).strip() for x in section.splitlines()]
    lines = [x for x in lines if x and not re.fullmatch(r'\d{1,4}', x)]
    starts = [i for i, line in enumerate(lines)
              if re.match(r'^(?:\[\d+\]|\d+[.)]\s+|[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\-]+,\s+[A-Z])', line)]
    if not starts and lines:
        starts = [0]
    candidates = []
    for pos, start in enumerate(starts[:max_items]):
        end = starts[pos + 1] if pos + 1 < len(starts) else len(lines)
        raw = ' '.join(lines[start:end]).strip()
        if len(raw) < 25:
            continue
        dois = extract_dois(raw)
        candidates.append(ReferenceCandidate(raw_text=raw, doi=dois[0] if dois else ''))
    return candidates
