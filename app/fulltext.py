"""Resolve public full text from provider metadata. No URL is accepted from a client."""
import re
from http.client import HTTPException
from itertools import chain, islice
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from defusedxml.common import DefusedXmlException
from xml.etree.ElementTree import ParseError

from . import scholarly as api
from .incoming import Unverified, pdf_contexts, xml_contexts

HOSTS = {
    'www.ebi.ac.uk', 'pmc.ncbi.nlm.nih.gov', 'arxiv.org', 'www.arxiv.org', 'ora.ox.ac.uk',
    'eprints.whiterose.ac.uk', 'www.mdpi.com', 'mdpi-res.com', 'www.nature.com',
    'link.springer.com', 'www.frontiersin.org', 'public-pages-files-2025.frontiersin.org',
    'journals.plos.org', 'www.sciltp.com', 'ojs.sciltp.com', 'media.sciltp.com', 'bura.brunel.ac.uk', 'www.jmlr.org', 'jmlr.org',
    'proceedings.mlr.press', 'openreview.net', 'aclanthology.org', 'openaccess.thecvf.com',
    'papers.nips.cc', 'proceedings.neurips.cc', 'ojs.aaai.org', 'ieeexplore.ieee.org'
}


def trusted(url):
    try:
        u = urlsplit(url)
        return (u.scheme == 'https' and u.netloc.lower() in HOSTS and not u.fragment
                and not re.search(r'[\s\\]', url))
    except ValueError:
        return False


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted(newurl):
            raise Unverified('跳转到尚不支持的全文站点。')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url):
    if not trusted(url):
        raise Unverified('不支持的全文地址。')
    req = Request(url, headers={'User-Agent': 'OpenSciResearch/0.6.0'})
    started = monotonic()
    data = bytearray()
    with build_opener(PublicRedirect()).open(req, timeout=14) as response:
        while chunk := response.read1(128 * 1024):
            if monotonic() - started > 35:
                raise Unverified('全文传输过慢，请稍后重试。')
            if len(data) + len(chunk) > 20_000_000:
                raise Unverified('全文超过 20 MB。')
            data.extend(chunk)
    return bytes(data)


def alternate_pdfs(citing, old):
    """The OA index may still advertise a publisher's retired download URL."""
    if not old or not citing.get('free'):
        return
    found = {old}
    if citing['doi']:
        try:
            meta = api.get_json(api.CR, api.CROSS + '/' + citing['doi'])['message']
            for entry in meta.get('link') or []:
                url = entry.get('URL')
                if entry.get('content-type') == 'application/pdf' and url and trusted(url) and url not in found:
                    found.add(url)
                    yield ('PDF', url, url)
        except api.LookupFailure:
            pass
    if citing.get('oa_id'):
        try:
            meta = api.get_json(api.OA, api.OPEN + '/' + citing['oa_id'], select='id,locations')
            for entry in meta.get('locations') or []:
                url = re.sub(r'^http://', 'https://', entry.get('pdf_url') or '')
                if entry.get('is_oa') and url and trusted(url) and url not in found:
                    found.add(url)
                    yield ('PDF', url, url)
        except api.LookupFailure:
            pass


def locate(target, citing):
    errors = []
    pdf, pmc = citing.get('pdf'), citing.get('pmcid')
    if not pdf and not pmc and citing.get('oa_id') and 'pdf' not in citing:
        try:
            metadata = api.openalex(api.get_json(api.OA, api.OPEN + '/' + citing['oa_id'], select=api.FIELDS))
            pdf, pmc = metadata.get('pdf'), metadata.get('pmcid')
        except api.LookupFailure as exc:
            errors.append(str(exc))
    if not pmc and citing['doi'] and not (pdf and trusted(pdf)):
        try:
            result = api.get_json(api.EPMC, api.EPMC_SEARCH, query='DOI:"' + citing['doi'] + '" AND OPEN_ACCESS:Y', format='json')
            pmc = next((w.get('pmcid') for w in result['resultList']['result']
                        if api.parse_doi(w.get('doi')) == citing['doi'] and w.get('pmcid')), None)
        except api.LookupFailure as exc:
            errors.append(str(exc))
    candidates = []
    if pmc and re.fullmatch(r'PMC\d+', pmc):
        url = 'https://www.ebi.ac.uk/europepmc/webservices/rest/' + pmc + '/fullTextXML'
        candidates.append(('XML', url, 'https://europepmc.org/articles/' + pmc))
        mirror = ('https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/?verb=GetRecord&metadataPrefix=pmc'
                  '&identifier=oai:pubmedcentral.nih.gov:' + pmc[3:])
        candidates.append(('XML', mirror, 'https://pmc.ncbi.nlm.nih.gov/articles/' + pmc + '/'))
    if pdf and trusted(pdf):
        candidates.append(('PDF', pdf, pdf))
    unmatched = None
    for kind, url, link in chain(candidates, islice(alternate_pdfs(citing, pdf), 2)):
        try:
            data = download(url)
            if kind == 'XML':
                hits = xml_contexts(data, target, citing)
            else:
                if b'%PDF-' not in data[:1024]:
                    raise Unverified('来源没有返回可读取的 PDF。')
                hits = pdf_contexts(data, target, citing)
            result = dict(status='matched' if hits else 'unmatched', format=kind, url=link, contexts=hits)
            if hits:
                return result
            unmatched = result
        except HTTPError as e:
            errors.append(f'{kind} 请求失败（{e.code}）。')
        except (OSError, HTTPException):
            errors.append(f'{kind} 连接失败或超时。')
        except Unverified as e:
            errors.append(str(e))
        except (ParseError, DefusedXmlException, RuntimeError, ValueError, RecursionError):
            errors.append(f'{kind} 文件解析失败。')
    if unmatched:
        return unmatched
    if errors:
        return dict(status='failed', reason=' '.join(errors), contexts=[])
    return dict(status='unavailable', reason='暂无受支持的开放全文入口。', contexts=[])
