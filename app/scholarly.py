"""Public scholarly metadata. Only identifiers and explicit search terms leave this PC."""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlencode
from urllib.request import Request, urlopen

from .references import DOI_RE

OA = 'OpenAlex'
OA_FREE = 'OpenAlex OA'
EPMC = 'Europe PMC'
EPMC_SEARCH = 'https://www.ebi.ac.uk/europepmc/webservices/rest/search'
CR = 'Crossref'
SS = 'Semantic Scholar'
OPEN = 'https://api.openalex.org/works'
CROSS = 'https://api.crossref.org/works'
SEMANTIC = 'https://api.semanticscholar.org/graph/v1/paper'
FIELDS = 'id,doi,title,publication_year,authorships,primary_location,cited_by_count,open_access,is_retracted,type,ids,best_oa_location'
SS_FIELDS = 'title,year,authors,externalIds,venue,isOpenAccess,citationCount,openAccessPdf'
PAGE_SIZE = 50


class LookupFailure(Exception):
    pass


def get_json(source, url, **params):
    headers = {'User-Agent': 'OpenSciResearch/0.6.0', 'Accept': 'application/json'}
    if source == OA and os.getenv('OPENALEX_API_KEY'):
        params['api_key'] = os.environ['OPENALEX_API_KEY']
    if source == SS and os.getenv('S2_API_KEY'):
        headers['x-api-key'] = os.environ['S2_API_KEY']
    if params:
        url += '?' + urlencode(params, safe=':,')
    try:
        with urlopen(Request(url, headers=headers), timeout=12) as response:
            raw = response.read(12_000_001)
            if len(raw) > 12_000_000:
                raise LookupFailure(f'{source} 返回数据过大，请缩小检索范围。')
            result = json.loads(raw)
            if not isinstance(result, dict) or 'error' in result:
                raise LookupFailure(f'{source} 未返回有效记录。')
            if source == OA and not ('id' in result or ('results' in result and 'meta' in result)):
                raise LookupFailure('OpenAlex 响应缺少记录。')
            if source == CR and not isinstance(result.get('message'), dict):
                raise LookupFailure('Crossref 响应缺少记录。')
            if source == SS and not ('data' in result or 'paperId' in result):
                raise LookupFailure('Semantic Scholar 响应缺少记录。')
            return result
    except HTTPError as e:
        explanation = {404: '未收录该论文或标识不匹配', 429: '请求限流，请稍后重试',
                       403: '拒绝访问，请检查服务权限', 401: '需要有效的 API 密钥'}
        raise LookupFailure(f'{source} {explanation.get(e.code, "请求失败")}（{e.code}）。') from None
    except (OSError, HTTPException, ValueError):
        raise LookupFailure(f'{source} 暂时无法连接或响应异常，请稍后重试。') from None


def parse_doi(value):
    text = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', (value or '').strip(), flags=re.I)
    text = unquote(text).rstrip('.,;:').lower()
    while text.endswith(')') and text.count('(') < text.count(')'):
        text = text[:-1]
    if DOI_RE.fullmatch(text) and not {'.', '..'}.intersection(text.split('/')):
        return text
    return ''


def paper(title, doi, year, venue, authors, count, source, **extra):
    return dict(title=(title or '').strip() or '题名缺失', doi=parse_doi(doi),
                year=year, venue=venue or '', authors=[name for name in authors if name],
                count=count, sources=[source], **extra)


def openalex(w):
    authors = [a.get('author') or {} for a in w.get('authorships') or []]
    ids = [a[k] for a in authors for k in ('id', 'orcid') if a.get(k)]
    venue = ((w.get('primary_location') or {}).get('source') or {}).get('display_name')
    return paper(w.get('title'), w.get('doi'), w.get('publication_year'), venue,
                 [a.get('display_name') for a in authors], w.get('cited_by_count'), OA,
                 oa_id=w['id'].split('/')[-1], author_ids=ids, kind=w.get('type'),
                 pmcid=((w.get('ids') or {}).get('pmcid') or '').rstrip('/').split('/')[-1],
                 pdf=(w.get('best_oa_location') or {}).get('pdf_url') if (w.get('open_access') or {}).get('is_oa') else None,
                 free=(w.get('open_access') or {}).get('is_oa'), retracted=w.get('is_retracted'))


def crossref(w):
    authors = w.get('author') or []
    names = [a.get('name') or ' '.join(filter(None, (a.get('given'), a.get('family')))) for a in authors]
    title = re.sub('<[^>]+>', '', (w.get('title') or [''])[0])
    updates = [x for x in w.get('updated-by') or [] if x.get('type') in ('retraction', 'withdrawal')]
    published = w.get('published-print') or w.get('published') or w.get('issued') or {}
    return paper(title, w.get('DOI'), published.get('date-parts', [[None]])[0][0],
                 (w.get('container-title') or [''])[0], names, w.get('is-referenced-by-count'), CR,
                 author_ids=[a['ORCID'] for a in authors if a.get('ORCID')], kind=w.get('type'),
                 retracted=bool(updates), notices=[parse_doi(x.get('DOI')) for x in updates])


def semantic(w):
    authors = w.get('authors') or []
    return paper(w.get('title'), (w.get('externalIds') or {}).get('DOI'), w.get('year'),
                 w.get('venue'), [a.get('name') for a in authors], w.get('citationCount'), SS,
                 ss_id=w.get('paperId'), free=w.get('isOpenAccess'),
                 pdf=(w.get('openAccessPdf') or {}).get('url') if w.get('isOpenAccess') else None,
                 author_ids=['s2:' + str(a['authorId']) for a in authors if a.get('authorId')])


def combine(first, other):
    for k, v in other.items():
        if k in ('sources', 'author_ids', 'notices'):
            first[k] = list(dict.fromkeys(first.get(k, []) + v))
        elif k in ('free', 'retracted') and v:
            first[k] = True
        elif first.get(k) in (None, '', []):
            first[k] = v
    return first


def unique(works):
    """Prefer stable IDs. Only bridge missing DOIs with a conservative bibliographic match."""
    found, by_id, by_text = [], {}, {}
    for w in works:
        keys = [(k, w[k]) for k in ('doi', 'oa_id', 'ss_id', 'pmcid') if w.get(k)]
        if not keys:
            continue
        prior = next((by_id[k] for k in keys if k in by_id), None)
        title = re.sub(r'\W+', '', w['title'].casefold())
        author = w['authors'][0].casefold() if w['authors'] else ''
        fingerprint = (title, w['year'], author)
        if len(title) >= 18 and author and w['year']:
            old = by_text.get(fingerprint)
            if prior is None and old and not (old['doi'] and w['doi']):
                prior = old
        if prior is None:
            prior = w
            found.append(w)
        else:
            combine(prior, w)
        for key in keys:
            by_id[key] = prior
        by_text[fingerprint] = prior
    return found


def search(query):
    doi = parse_doi(query)
    path = quote(doi, safe='/()')

    def primary():
        if doi:
            return [openalex(get_json(OA, f'{OPEN}/https://doi.org/{path}', select=FIELDS))]
        data = get_json(OA, OPEN, search=query, select=FIELDS, per_page=20)
        return [openalex(w) for w in data['results']]

    def supplementary():
        if doi:
            return [crossref(get_json(CR, f'{CROSS}/{path}')['message'])]
        data = get_json(CR, CROSS, **{'query.title': query, 'rows': 10})
        return [crossref(w) for w in data['message']['items']]

    works, warnings = [], []
    with ThreadPoolExecutor(2) as pool:
        for task in [pool.submit(primary), pool.submit(supplementary)]:
            try:
                works.extend(task.result())
            except LookupFailure as e:
                warnings.append(str(e))
    if doi and not any(w.get('oa_id') for w in works):
        try:
            works.append(semantic(get_json(SS, f'{SEMANTIC}/DOI:{path}', fields=SS_FIELDS)))
        except LookupFailure as e:
            warnings.append(str(e))
    return unique(works), warnings


def europe_citations(target, page):
    doi = target['doi']
    if not doi or not re.fullmatch(r'10\.\d{4,9}/[-._;()/:a-z0-9]+', doi):
        raise LookupFailure('Europe PMC 需要有效的 DOI。')
    if not target.get('pmid'):
        results = get_json(EPMC, EPMC_SEARCH, query=f'DOI:"{doi}"', format='json')['resultList']['result']
        target['pmid'] = next((r.get('pmid') for r in results if parse_doi(r.get('doi')) == doi and r.get('pmid')), None)
    if not target['pmid']:
        raise LookupFailure('此 DOI 暂未匹配到 PubMed 编号，可尝试 OpenAlex 开放获取。')
    cursor = '*' if page == 1 else target.get('cursor')
    data = get_json(EPMC, EPMC_SEARCH, query=f'CITES:{target["pmid"]}_MED AND OPEN_ACCESS:Y AND IN_EPMC:Y',
                    format='json', pageSize=PAGE_SIZE, cursorMark=cursor)
    target['cursor'] = data.get('nextCursorMark')
    rows = []
    for w in data['resultList']['result']:
        pmcid = w.get('pmcid')
        if not pmcid:
            continue
        year = w.get('pubYear') or ''
        rows.append(paper(w.get('title'), w.get('doi'), int(year) if year.isdigit() else None,
                          w.get('journalTitle'), (w.get('authorString') or '').rstrip('.').split(', '),
                          w.get('citedByCount'), EPMC, pmcid=pmcid, free=True))
    total = data['hitCount']
    return rows, total, bool(target['cursor']) and page * PAGE_SIZE < total


def citing(target, source, page):
    """Fetch incoming edges only. Never use referenced_works or Crossref reference lists."""
    doi = quote(target['doi'], safe='/()')
    if source == EPMC:
        return europe_citations(target, page)
    if source in (OA, OA_FREE):
        if not target.get('oa_id'):
            if not doi:
                raise LookupFailure('缺少 OpenAlex 标识与 DOI，无法使用此来源。')
            combine(target, openalex(get_json(OA, f'{OPEN}/https://doi.org/{doi}', select=FIELDS)))
        scope = 'cites:' + target['oa_id']
        if source == OA_FREE:
            scope += ',open_access.is_oa:true'
        data = get_json(OA, OPEN, filter=scope, select=FIELDS, per_page=PAGE_SIZE, page=page,
                        sort='cited_by_count:desc' if source == OA_FREE else 'publication_date:desc')
        total = data['meta']['count']
        return [openalex(w) for w in data['results']], total, page * PAGE_SIZE < total
    if not target.get('ss_id') and not doi:
        raise LookupFailure('缺少 Semantic Scholar 标识与 DOI，无法使用此来源。')
    ref = target.get('ss_id') or 'DOI:' + doi
    data = get_json(SS, f'{SEMANTIC}/{ref}/citations', fields=SS_FIELDS,
                    offset=(page - 1) * PAGE_SIZE, limit=PAGE_SIZE)
    return [semantic(row['citingPaper']) for row in data['data'] if row.get('citingPaper')], data.get('total'), data.get('next') is not None


def check_doi(target, email):
    path = quote(target['doi'], safe='/()')
    warnings = []
    if path and CR not in target['sources']:
        try:
            combine(target, crossref(get_json(CR, f'{CROSS}/{path}')['message']))
        except LookupFailure as e:
            warnings.append(str(e))
    if email and path:
        try:
            info = get_json('Unpaywall', f'https://api.unpaywall.org/v2/{path}', email=email)
            if isinstance(info.get('is_oa'), bool):
                target['unpaywall'] = info['is_oa']
                target['free'] = target.get('free') or info['is_oa']
        except LookupFailure as e:
            warnings.append(str(e))
    return warnings
