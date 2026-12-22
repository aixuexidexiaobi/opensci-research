import { useState, memo } from 'react'
import { ArrowRight, ArrowUpRight, ChevronLeft, ChevronRight, LockOpen, Search } from 'lucide-react'

import type { ReactNode } from 'react'
import type { Evidence } from './EvidenceBoard'
export type Source = 'OpenAlex' | 'Semantic Scholar' | 'OpenAlex OA' | 'Europe PMC'
export type Work = {
  pmcid?: string, has_pdf?: boolean, evidence?: Evidence,
  key?: string, title: string, authors: string[], doi: string, oa_id?: string, ss_id?: string,
  count?: number, year?: number, venue: string, free?: boolean, sources: string[],
  shared?: string, retracted?: boolean, notices?: string[], unpaywall?: boolean
}

export function Meta({work}: {work: Work}) {
  const names = work.authors.slice(0, 3).join(', ') + (work.authors.length > 3 ? ' 等' : '')
  return <div className="meta">
    {names && <span title={work.authors.join(', ')}>{names}</span>}
    {work.year && <span title="学术数据库收录的发表年份">{work.year}</span>}
    {work.venue && <span>{work.venue}</span>}
    {work.free && <b className="tag"><LockOpen size={13}/>开放获取</b>}
    {work.retracted && <b className="tag warn">已标记撤稿</b>}
    {work.shared && <b className="tag caution">{work.shared === 'id' ? '作者标识重合' : '作者同名 · 待核实'}</b>}
  </div>
}

export function Original({w}: {w: Work}) {
  const href = w.doi ? 'https://doi.org/' + w.doi : w.oa_id ? 'https://openalex.org/' + w.oa_id :
    w.ss_id ? 'https://www.semanticscholar.org/paper/' + w.ss_id : ''
  return href ? <a href={href} target="_blank" rel="noreferrer">{w.doi || '来源页面'}<ArrowUpRight size={15}/></a> : null
}

export function Papers({works, select, action}: {works: Work[], select?: (k: string) => void, action?: (w: Work) => ReactNode}) {
  const [page, setPage] = useState(0)
  const [year, setYear] = useState('')
  const [author, setAuthor] = useState('')
  const [free, setFree] = useState(false)
  const [exclude, setExclude] = useState(false)
  const [sort, setSort] = useState(select ? 'default' : 'year')
  const [source, setSource] = useState('')
  const filtered = works.filter(w => (!free || w.free) && (!exclude || w.shared !== 'id') &&
    (!year || String(w.year) === year) && (!source || w.sources.includes(source)) &&
    (!author || [w.title, w.doi, w.venue, ...w.authors].join(' ').toLowerCase().includes(author.trim().toLowerCase())))
  if (sort === 'count') filtered.sort((a, b) => (b.count ?? -1) - (a.count ?? -1))
  if (sort === 'year') filtered.sort((a, b) => (b.year ?? 0) - (a.year ?? 0))
  const years = [...new Set(works.flatMap(w => w.year ? [w.year] : []))].sort((a, b) => b - a)
  const pages = Math.ceil(filtered.length / 10)
  const here = Math.min(page, Math.max(0, pages - 1))
  const reset = () => { setYear(''); setFree(false); setSource(''); setExclude(false); setAuthor(''); setPage(0) }
  const turn = (n: number) => { setPage(n); document.querySelector('.results')?.scrollIntoView({block:'start'}) }
  return <div className="results">
    <div className="filters" onChange={() => setPage(0)}>
      <div className="row"><h3>筛选</h3><button onClick={reset}>重置</button></div>
      <label className="find"><Search size={17}/><input placeholder="标题、作者或期刊" aria-label="在已加载结果中查找" value={author} onChange={e => setAuthor(e.target.value)}/></label>
      <label>发表年份<select value={year} onChange={e => setYear(e.target.value)}>
        <option value="">全部年份</option>{years.map(y => <option key={y}>{y}</option>)}</select></label>
      <label>数据来源<select value={source} onChange={e => setSource(e.target.value)}>
        <option value="">全部来源</option>{[...new Set(works.flatMap(w => w.sources))].map(s => <option key={s}>{s}</option>)}</select></label>
      <label className="check"><input type="checkbox" checked={free} onChange={e => setFree(e.target.checked)}/>仅开放获取</label>
      {!select && <><label className="check"><input type="checkbox" checked={exclude} onChange={e => setExclude(e.target.checked)}/>排除作者自引</label>
        <small>仅排除作者标识重合的论文。同名或缺少标识的记录仍会保留。</small></>}
      <small>筛选和排序仅作用于已加载的论文。</small>
    </div>
    <section>
      <div className="row">
        <h3>{select ? '候选论文' : '施引论文'} <em>{filtered.length}</em> 篇</h3>
        <select aria-label="排序" value={sort} onChange={e => {setSort(e.target.value); setPage(0)}}>
          <option value="default">来源顺序</option><option value="year">最新发表</option><option value="count">被引量优先</option>
        </select>
      </div>
      {filtered.slice(here * 10, here * 10 + 10).map(w =>
        <article key={w.key || w.doi || w.oa_id || w.ss_id}>
          <h3>{w.title}</h3>
          <Meta work={w}/>
          <div className="links"><Original w={w}/>
            {w.count != null && <span title={w.sources[0] + ' 统计的这篇论文的被引量'}>被引 {w.count.toLocaleString()}</span>}
            <small>{w.sources.join(' · ')}</small>
            {select && <button onClick={() => select(w.key!)}>查看谁引用了它 <ArrowRight size={16}/></button>}
          </div>
          {action?.(w)}
        </article>)}
      {!filtered.length && <p className="empty">没有符合条件的论文。<button onClick={reset}>重置筛选</button></p>}
      {pages > 1 && <div className="pager">
        <button aria-label="上一页" disabled={!here} onClick={() => turn(here-1)}><ChevronLeft/></button>
        {Array.from({length: Math.min(5, pages)}, (_, i) => i + Math.max(0, Math.min(pages-5, here-2)))
          .map(i => <button key={i} className={here === i ? 'active' : ''} onClick={() => turn(i)}>{i+1}</button>)}
        <button aria-label="下一页" disabled={here >= pages-1} onClick={() => turn(here+1)}><ChevronRight/></button>
      </div>}
    </section>
  </div>
}

// Three attractors and deterministic particle trails from the approved homepage.
export const Swarm = memo(function Swarm() {
  const points = [[188, 80], [395, 148], [608, 77]]
  return <svg className="swarm" viewBox="0 0 800 206" aria-hidden="true">
    <defs><radialGradient id="gold"><stop stopColor="#fffab9"/><stop offset="1" stopColor="#ef9407"/></radialGradient></defs>
    {Array.from({length:24}, (_, i) => <path key={i} fill="none" stroke="#058c79" opacity={.10 + (i%4)*.05}
      strokeWidth=".8" d={'M188 80 C255 ' + (-30 + i*8) + ' 350 ' + (20+i*7) + ' 395 148 C480 ' + (128+i*3) + ' 535 ' + (-42+i*9) + ' 608 77'}/>)}
    {points.map(([x,y], j) => <g key={j} transform={'translate('+x+' '+y+') scale(1 '+(j === 1 ? .72 : 1)+')'}>
      {Array.from({length:56}, (_, i) => <path key={i} stroke="#048873" fill="none" opacity=".23" strokeWidth=".8"
        transform={'scale(1.6 1) rotate(' + i*137.5 + ')'} d={'M0 0 Q-3 -25 '+(i%7*7+12)+' '+(-23-i%11*5)}/>)}
      {Array.from({length:480}, (_, i) => {
        const r = Math.pow(((i*163)%487)/487, 1.9)*86
        return <circle key={i} cx={1.88*r*Math.cos(i*2.4+j)} cy={r*Math.sin(i*2.4+j)}
          r={.44+(i%5)*.13} fill="#008e79" opacity={.26+(i%6)*.12}/>
      })}
      <circle r="5" fill="url(#gold)"/>
    </g>)}
  </svg>
})
