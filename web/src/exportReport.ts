import type { Work } from './Papers'
import { decision, labels, kinds } from './EvidenceBoard'

// Escape every field, including publisher metadata and user notes. No executable content is exported.
function html(s?: string) {
  return (s || '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
    .replaceAll('"','&quot;').replaceAll("'",'&#39;')
}

function link(url?: string, name='查看原文') {
  return url?.startsWith('https://') ? '<a rel="noreferrer" href="'+html(url)+'">'+html(name)+'</a>' : ''
}

function title(w: Work) {
  return '<div class="meta">'+html([w.authors.slice(0,4).join(', '),w.year,w.venue,w.sources.join(' · ')].filter(Boolean).join('　'))+
    '　'+(w.doi ? link('https://doi.org/'+w.doi,w.doi) : '')+(w.retracted?'　<strong>已标记撤稿</strong>':'')+'</div>'
}

export function exportReport(target: Work, works: Work[]) {
  const checked = works.filter(w => w.evidence)
  const full = checked.filter(w => w.evidence?.format)
  const matched = full.filter(w => w.evidence?.contexts.length)
  const hits = matched.flatMap(w => w.evidence!.contexts)
  const content = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
    '<meta name="viewport" content="width=device-width, initial-scale=1">',
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
    '<title>引文报告 · '+html(target.title)+'</title>',
    '<style>body{max-width:960px;margin:36px auto;padding:0 5%;font:16px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;color:#142329;overflow-wrap:anywhere}',
    'a,b{color:#007c6d}header{border-top:4px solid #078774;padding-top:16px}h1,h2{line-height:1.35}h2{font-size:20px}',
    '.meta,small{color:#586975;font-size:14px}.counts,blockquote{background:#eef8f6;padding:14px 18px;margin:16px 0}',
    'article{border-top:1px solid #ccd9da;margin-top:24px}section{padding:10px 0;break-inside:avoid}strong{color:#933e27}',
    'blockquote{border-left:3px solid #008574}summary{cursor:pointer}p{margin:8px 0}footer{margin-top:30px;color:#54626b;font-size:14px}</style>',
    '<header><b>OpenSci Research　/　引文分析</b>　'+html(new Date().toLocaleString('zh-CN'))+'</header>',
    '<h1>'+html(target.title)+'</h1>', title(target),
    '<div class="counts">收集 '+works.length+' 篇　检查 '+checked.length+' 篇　获得全文 '+full.length+' 篇　定位 '+matched.length+' 篇　共 '+hits.length+' 条引文<br>',
    kinds.map(k=>labels[k]+' '+hits.filter(h=>decision(h)===k).length).join('　')+'</div>',
    '<p>统计基于本机已加载的施引论文。同一篇论文可能有多处引用。未取得全文或未定位原文的论文不计入立场统计。</p>']
  for (const w of matched) {
    const ev = w.evidence!
    content.push('<article><h2>'+html(w.title)+'</h2>',title(w))
    for (const c of ev.contexts) {
      const place = c.page?'PDF 第 '+c.page+' 页':'正文第 '+c.paragraph+' 段'
      const source = c.manual?'人工复核':c.ai?'AI · '+c.ai.model:'尚未判定'
      content.push('<section><b>'+labels[decision(c)]+'</b>　'+html(source)+'　'+html(c.section)+' · '+place+'　',
        ev.local?'本机补充的施引 PDF':link(ev.url+(c.page?'#page='+c.page:'')), c.grouped?'　<strong>合并引用</strong>':'',
        '<blockquote>'+html(c.sentence)+'</blockquote>')
      if (!c.manual && !c.ai) content.push('<p>本机初筛（不计入判读）　'+html(c.hint.reason)+(c.hint.cue?'　“'+html(c.hint.cue)+'”':'')+'</p>')
      if (c.manual?.reason) content.push('<p>复核依据　'+html(c.manual.reason)+'</p>')
      if (c.ai) content.push('<p>AI 建议 · '+html(c.ai.model)+' · '+labels[c.ai.stance]+'　'+html(c.ai.reason)+'</p><p>逐字引句　'+html(c.ai.quote)+'</p>')
      content.push('<details><summary>上下文与匹配条目</summary><p>'+html(c.before.join(' '))+' <b>'+html(c.sentence)+'</b> '+html(c.after.join(' '))+
        '</p><small>'+html(c.method)+'　'+html(c.reference)+'</small></details></section>')
    }
    content.push('</article>')
  }
  content.push('<footer>报告保留导出时的判断。模型可能出错，合并引用的立场需要回到原文核实。来源链接需要联网打开。</footer></html>')
  const url = URL.createObjectURL(new Blob([content.join('')],{type:'text/html;charset=utf-8'}))
  const a = document.createElement('a')
  a.href = url
  a.download = 'OpenSci-引文报告-'+target.title.replace(/[^\p{L}\p{N}]+/gu,'-').slice(0,55)+'.html'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 30000)
}
