"""从本地论文提取数字型引文上下文，并给出可解释的启发式立场标签。

注意：这是本地候选分析，不等同于经过人工/模型复核的 Scite Smart Citation。
"""
import re
from dataclasses import dataclass
from .references import REF_HEAD_RE
from .db import get_pages, get_references, replace_citation_contexts

NUMERIC_CITATION_RE = re.compile(r'\[(\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*)\]')
SENTENCE_SPLIT_RE = re.compile(r'(?<=[.!?。！？])\s+')

SUPPORT_CUES = (
    'support', 'supports', 'supported', 'confirm', 'confirms', 'confirmed',
    'is consistent with', 'agree with', 'in accordance with', 'demonstrate',
    'demonstrates', '验证了', '证实', '支持', '与.*一致', '表明', '证明'
)
CONTRAST_CUES = (
    'however', 'in contrast', 'contrary', 'disagree', 'challenge', 'challenged',
    'inconsistent', 'limitations', 'fails to', 'unlike', 'whereas', 'although',
    '然而', '相反', '不同于', '不一致', '质疑', '不足', '局限', '未能', '矛盾'
)

@dataclass
class CitationContext:
    reference_number: int
    reference_text: str
    page_number: int
    marker: str
    context: str
    stance: str
    confidence: float
    reason: str


def _expand_numbers(raw: str):
    values = []
    for part in re.split(r'[,;]', raw):
        part = part.strip()
        m = re.fullmatch(r'(\d+)\s*[–-]\s*(\d+)', part)
        if m:
            start, end = map(int, m.groups())
            if end >= start and end - start <= 30:
                values.extend(range(start, end + 1))
        elif part.isdigit():
            values.append(int(part))
    return sorted(set(values))


def _classify(text: str):
    lower = text.lower()
    contrast = [cue for cue in CONTRAST_CUES if cue in lower]
    support = [cue for cue in SUPPORT_CUES if cue in lower]
    if contrast and not support:
        return 'Contrasting（反驳/质疑候选）', 0.68, '命中对比或质疑表达：' + '、'.join(contrast[:3])
    if support and not contrast:
        return 'Supporting（支持候选）', 0.68, '命中支持或验证表达：' + '、'.join(support[:3])
    if contrast and support:
        return 'Mentioning（需复核）', 0.35, '同时出现支持与对比线索，无法可靠判定'
    return 'Mentioning（仅提及候选）', 0.45, '未发现明确支持或反驳词语'


def analyze_paper_citations(paper_id: int):
    pages = get_pages(paper_id)
    refs = get_references(paper_id)
    results = []
    for page in pages:
        body = page['page_text'] or ''
        heading = REF_HEAD_RE.search(body)
        if heading:
            body = body[:heading.start()]
        text = re.sub(r'\s+', ' ', body)
        # 逐个匹配数字型引用；取包含标记的句子及相邻句，保留原页码。
        for match in NUMERIC_CITATION_RE.finditer(text):
            numbers = _expand_numbers(match.group(1))
            if not numbers:
                continue
            left = max(text.rfind('\n', 0, match.start()) + 1, 0)
            right_candidates = [p for p in (text.find('\n', match.end()),) if p >= 0]
            right = right_candidates[0] if right_candidates else len(text)
            line = text[left:right].strip()
            if len(line) < 35:
                # PDF 文本换行时，将局部窗口扩大到约 500 字符。
                left = max(0, match.start() - 220)
                right = min(len(text), match.end() + 280)
                line = re.sub(r'\s+', ' ', text[left:right]).strip()
            # Sentence window around marker; sentence splitting is language-agnostic enough for MVP.
            sentences = SENTENCE_SPLIT_RE.split(re.sub(r'\s+', ' ', text))
            offset = 0
            selected = ''
            for idx, sentence in enumerate(sentences):
                end = offset + len(sentence)
                if offset <= match.start() <= end or (offset <= match.end() <= end):
                    selected = sentences[idx]
                    break
                offset = end + 1
            context = (selected or line).strip()
            if not context:
                continue
            for number in numbers:
                if 1 <= number <= len(refs):
                    stance, confidence, reason = _classify(context)
                    results.append(CitationContext(number, refs[number-1]['raw_text'], page['page_number'],
                                                   f'[{number}]', context, stance, confidence, reason))
        if heading:
            break
    # 去重：同一页、同一参考文献、同一上下文只保留一次。
    unique = {}
    for item in results:
        key = (item.reference_number, item.page_number, item.context)
        unique[key] = item
    final = list(unique.values())
    replace_citation_contexts(paper_id, [item.__dict__ for item in final])
    return final
