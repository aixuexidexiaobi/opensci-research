"""Match a known target to a citing work's bibliography, then find its in-text markers."""
import re
import unicodedata

from .pdf_text import read_pdf
from defusedxml import ElementTree

from .references import DOI_RE, REF_HEAD_RE
from .scholarly import parse_doi

NUM = re.compile(r'[\[［]\s*(\d{1,4}(?:\s*[,，;；–—-]\s*\d{1,4})*)\s*[\]］](?:\s*[-–—]\s*[\[［]\s*(\d{1,4})\s*[\]］])?')
NUMBERED = re.compile(r'(?m)^\s*(?:[\[［]\s*(\d{1,4})\s*[\]］]|(\d{1,4})[.)])\s*(?=\D)')
NAME = re.compile(r"(?m)^([A-Z][\w’'-]+),\s+[A-Z]\.[^\n]{0,180}?\(((?:19|20)\d\d[a-z]?)\)")
BOUNDARY = re.compile(r'(?<=[.!?])\s+|(?<=[。！？])\s*')
SECTION = re.compile(r'(?im)^(?:[IVX\d.]+\s+)?(introduction|background|methods|materials and methods|'
                     r'related work|experiments|results(?: and discussion)?|discussion|conclusions?|引言|方法|讨论|结论)\s*$')


class Unverified(Exception):
    """The retrieved article could not be tied to the selected citing record."""


def plain(s):
    return ' '.join(s.split())


def compact(text):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', text).casefold())


def match_ref(target, text, dois=None):
    ids = [parse_doi(d) for d in (dois or DOI_RE.findall(text))]
    if target['doi'] and any(ids):
        return 'DOI' if target['doi'] in ids else ''
    title = compact(target['title'])
    return '完整题名' if len(title) >= 15 and title in compact(text) else ''


def sentences(text):
    start = 0
    for split in BOUNDARY.finditer(text):
        if re.search(r'\b(?:[A-Z]|et al|e\.g|i\.e|Fig|Figs|Eq|Dr|vs)\.$', text[max(0, split.start()-12):split.start()]):
            continue
        if split.start() > start:
            yield text[start:split.start()]
        start = split.end()
    if start < len(text):
        yield text[start:]


def context(lines, i, marker, reference, method, grouped, **location):
    return dict(before=lines[max(0, i-3):i], sentence=lines[i], after=lines[i+1:i+4],
                marker=marker, reference=reference[:900], method=method, grouped=grouped, **location)


def xml_contexts(raw, target, citing):
    root = ElementTree.fromstring(raw)
    for node in root.iter():
        node.tag = node.tag.rsplit('}', 1)[-1]
    if root.tag == 'OAI-PMH':
        root = root.find('./GetRecord/record/metadata/article')
        if root is None:
            raise Unverified('PMC 暂无可用的开放全文。')
    meta = root.find('./front/article-meta')
    if meta is None or root.find('body') is None:
        raise Unverified('缺少可核实的文章正文。')
    doi = parse_doi(meta.findtext('article-id[@pub-id-type="doi"]'))
    title = ''.join(meta.find('title-group').itertext()) if meta.find('title-group') is not None else ''
    if not (doi == citing['doi'] if doi and citing['doi'] else match_ref(citing, title)):
        raise Unverified('全文标识与施引论文不一致。')
    refs = {}
    numbered = {}
    for ref in root.findall('.//ref-list/ref'):
        raw_ref = plain(' '.join(ref.itertext()))
        method = match_ref(target, raw_ref, [n.text for n in ref.findall('.//pub-id[@pub-id-type="doi"]') if n.text])
        if method and ref.get('id'):
            refs[ref.get('id')] = (raw_ref, method)
            label = (ref.findtext('label') or '').strip(' []().')
            if label.isdigit():
                numbered[int(label)] = ref.get('id')
    if not refs:
        return []
    body = root.find('body')
    for node in body.iter('ref-list'):
        node.clear()
    parents = {c:p for p in body.iter() for c in p}
    hits = []
    blocks = {}
    for p in body.iter('p'):
        sec = p
        while sec in parents and sec.tag != 'sec':
            sec = parents[sec]
        blocks.setdefault(sec, []).append(p)
    for paragraph, p in enumerate(body.iter('p'), 1):
        links = [n for n in p.iter('xref') if n.get('ref-type') == 'bibr']
        matched = {}
        for idx, n in enumerate(links):
            rid = next((r for r in n.get('rid', '').split() if r in refs), None)
            marker = plain(''.join(n.itertext()))
            if not rid and idx+1 < len(links) and (n.tail or '').strip() in ('–', '—', '-'):
                end = plain(''.join(links[idx+1].itertext()))
                if marker.isdecimal() and end.isdecimal():
                    rid = next((v for k, v in numbered.items() if int(marker) < k < int(end)), None)
                    marker += (n.tail or '') + end
            if rid:
                matched[idx] = (rid, marker)
            n.text = '\ue000' + str(idx) + '\ue001' + (n.text or '')
        if not matched:
            continue
        sec = p
        while sec in parents and sec.tag != 'sec':
            sec = parents[sec]
        heading = sec.find('title')
        section = plain(''.join(heading.itertext())) if heading is not None else '正文'
        tag = re.compile('\ue000([0-9]+)\ue001')
        tagged = list(sentences(plain(''.join(p.itertext()))))
        lines = [tag.sub('', s) for s in tagged]
        siblings = blocks[sec]
        position = siblings.index(p)
        # Stay in this section. Cross paragraph boundaries without crossing into the references.
        def adjacent(nodes):
            text = plain(' '.join(''.join(node.itertext()) for node in nodes))
            return list(sentences(tag.sub('', text)))
        preceding = adjacent(siblings[max(position-3, 0):position])[-3:]
        following = adjacent(siblings[position+1:position+4])[:3]
        for i, line in enumerate(tagged):
            indices = [int(x) for x in tag.findall(line) if int(x) in matched]
            if not indices:
                continue
            rid, marker = matched[indices[0]]
            reference, method = refs[rid]
            group = len(tag.findall(line)) > 1 or len(links[indices[0]].get('rid', '').split()) > 1
            hits.append(context(preceding + lines + following, len(preceding)+i, marker, reference,
                                method + ' · XML 交叉引用', group,
                                section=section, paragraph=paragraph, rid=rid))
    return hits


def includes(match, number):
    parts = re.split(r'[,，;；]', match[1])
    for part in parts:
        ends = [int(x) for x in re.split('[-–—]', part)]
        if ends[0] <= number <= (int(match[2]) if match[2] else ends[-1]):
            return True
    return False


def find_entries(refs, target):
    entries = list(NUMBERED.finditer(refs))
    named = list(NAME.finditer(refs))
    use_names = len(named) > len(entries)
    entries = named if use_names else entries
    for i, start in enumerate(entries):
        reference = plain(refs[start.start():entries[i+1].start() if i+1 < len(entries) else None])
        method = match_ref(target, reference)
        if not method:
            continue
        if not use_names:
            yield int(start[1] or start[2]), reference, method
            continue
        name, year = start.groups()
        other = [n for n in named if n[1] == name and n[2] == year]
        if len(other) > 1:
            second = re.search(r'\.,\s+([\w’\'-]+),\s+[A-Z]\.', start[0])
            if not second or sum(second[0] in item[0] for item in other) != 1:
                continue
            name = re.escape(name) + r',\s*' + re.escape(second[1]) + ','
        else:
            name = re.escape(name)
        pattern = r'\b' + name + r'(?:\s+(?:et al\.?|(?:&|and)\s+[\w-]+))?,?\s*\(?' + year + r'\b\)?'
        yield re.compile(pattern, re.I), reference, method


def pdf_contexts(raw, target, citing, *, local=False, recognized=None):
    try:
        doc = read_pdf(raw)
    except ValueError as exc:
        raise Unverified(str(exc)) from exc
    title = doc['title']
    if local and recognized:
        for i, text in enumerate(doc['pages']):
            if not text.strip() and str(i+1) in recognized:
                doc['pages'][i] = recognized[str(i+1)]
    pages = [re.sub(r'(?m)^[ \t]*\d{1,4}[ \t]*\n', '', page.replace('\f',' ')) for page in doc['pages']]
    if not any(t.strip() for t in pages):
        raise Unverified('没有可读取的文字，可能是扫描件。')
    first = REF_HEAD_RE.split('\n'.join(pages[:2]), maxsplit=1)[0]
    if local:
        header = REF_HEAD_RE.split(pages[0], maxsplit=1)[0]
        ids = {parse_doi(d) for d in DOI_RE.findall(header)} - {''}
        actual = compact(citing['title'])
        in_title = len(actual) >= 15 and (actual == compact(title) or actual in compact(first))
        correct_doi = citing.get('doi') and citing['doi'] in ids
        if (citing.get('doi') and ids and not correct_doi) or not (correct_doi or in_title):
            raise Unverified('请选中这篇施引论文的 PDF。首页 DOI 或完整题名与所选记录不符。')
    elif not (match_ref(citing, first) or match_ref(citing, title) or
            (len(compact(citing['title'])) >= 15 and compact(citing['title']) in compact(first))):
        raise Unverified('PDF 首页与施引论文的题名或 DOI 未能匹配。')
    text = '\n\f\n'.join(pages)
    heading = REF_HEAD_RE.search(text)
    if not heading:
        return []
    entries = list(find_entries(text[heading.end():], target))
    hits = []
    for page, content in enumerate(text[:heading.start()].split('\f'), 1):
        # Never carry an inferred heading across pages: intervening headings can be missed.
        section = '正文'
        parts = SECTION.split(content)
        for pos in range(0, len(parts), 2):
            if pos:
                section = parts[pos-1]
            lines = list(sentences(plain(parts[pos])))
            for i, line in enumerate(lines):
                for entry, ref, method in entries:
                    if isinstance(entry, int):
                        markers = list(NUM.finditer(line))
                        match = next((m for m in markers if includes(m, entry)), None)
                        grouped = len(markers) > 1 or bool(match and (match[2] or not match[1].isdigit()))
                    else:
                        match = entry.search(line)
                        grouped = len(re.findall(r'\b(?:19|20)\d{2}\b', line)) > 1
                    if match:
                        label = method + (' · OCR' if recognized else '')
                        hits.append(context(lines, i, match[0], ref, label + (' · 编号' if isinstance(entry, int) else ' · 作者年份'),
                                            grouped, section=section, page=page))
                        break
    return hits
