"""可选联网 DOI 核验：通过 Crossref 公共 REST API 查询元数据。"""
import json
import urllib.error
import urllib.parse
import urllib.request
from .db import cache_doi_verification, get_doi_verification


def verify_doi(doi: str, timeout: int = 12):
    doi = (doi or '').strip().lower()
    if not doi:
        raise ValueError('当前论文没有识别到 DOI。')
    cached = get_doi_verification(doi)
    if cached:
        try:
            return json.loads(cached['metadata_json'])
        except Exception:
            pass
    url = 'https://api.crossref.org/works/' + urllib.parse.quote(doi, safe='')
    req = urllib.request.Request(url, headers={
        'User-Agent': 'OpenSciResearch/0.3.0 (local academic metadata verification)',
        'Accept': 'application/json'
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode('utf-8'))
        msg = payload.get('message', {})
        metadata = {
            'status': 'verified', 'doi': msg.get('DOI', doi),
            'title': (msg.get('title') or [''])[0],
            'authors': [((a.get('given', '') + ' ' + a.get('family', '')).strip()) for a in msg.get('author', [])],
            'container_title': (msg.get('container-title') or [''])[0],
            'published': msg.get('published-print') or msg.get('published-online') or msg.get('created') or {},
            'type': msg.get('type', ''), 'publisher': msg.get('publisher', ''),
            'url': msg.get('URL', '')
        }
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            metadata = {'status': 'not_found', 'doi': doi, 'message': 'Crossref 未找到该 DOI。'}
        else:
            raise RuntimeError(f'Crossref 查询失败，HTTP {exc.code}') from exc
    except Exception as exc:
        raise RuntimeError(f'DOI 核验失败：{exc}') from exc
    cache_doi_verification(doi, metadata)
    return metadata
