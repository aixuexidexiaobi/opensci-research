import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ArrowLeft, ArrowRight, CircleHelp, FileText, History, Menu, Network, Paperclip, Plus, Power, RefreshCw, Search, Settings, X } from 'lucide-react'
import { Meta, Original, Papers, Swarm, type Source, type Work } from './Papers'
import book from '../book.svg'
import './style.css'
import { post } from './api'
import { EvidenceBoard } from './EvidenceBoard'
import './evidence.css'
import { exportReport } from './exportReport'

type Result = {works: Work[], updated: number, cached: boolean, warnings: string[]}
type Page = {total: number | null, more: boolean, page: number, updated: number}
type Report = Result & {target: Work, pages: Partial<Record<Source, Page>>, added: number}
type Recent = {title: string, key: string, size: number, updated: number}
const sources: Source[] = ['OpenAlex', 'Semantic Scholar', 'OpenAlex OA', 'Europe PMC']
const date = (n: number) => new Date(n*1000).toLocaleString('zh-CN', {hour12:false})

function App() {
  const [collapsed, collapse] = useState(false)
  const [query, setQuery] = useState('')
  const [searched, setSearched] = useState('')
  const [result, setResult] = useState<Result>()
  const [report, setReport] = useState<Report>()
  const [history, setHistory] = useState<Recent[]>([])
  const [view, setView] = useState<'search'|'report'|'history'>('search')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [hint, setHint] = useState<string[]>()
  const [email, setEmail] = useState('')
  const [modal, show] = useState('')
  const [closed, close] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const home = view === 'search' && !result
  const title = view === 'search' ? '文献检索' : view === 'report' ? '引文分析' : '检索记录'
  const loadHistory = () => post<Recent[]>('history').then(setHistory).catch(e => setError(e.message))
  useEffect(() => {void loadHistory()}, [])
  useEffect(() => {if (modal) dialog.current?.showModal(); else dialog.current?.close()}, [modal])

  async function run(label: string, job: () => Promise<void>) {
    if (busy) return
    setBusy(label)
    setError('')
    try { await job() } catch (e) {setError((e as Error).message)}
    finally {setBusy('')}
  }
  function navigate(next: typeof view) {
    setError('')
    setView(next)
    window.scrollTo(0,0)
  }
  function fresh() {
    setResult(undefined)
    setHint(undefined)
    setQuery('')
    navigate('search')
    requestAnimationFrame(() => input.current?.focus())
  }
  function search(q: string, refresh=false) {
    if (!q.trim()) return
    void run('正在匹配题名和 DOI…', async () => {
      const data = await post<Result>('search', {query:q.trim(), refresh})
      setSearched(q.trim())
      setQuery(q.trim())
      setResult(data)
      setHint(undefined)
      navigate('search')
    })
  }
  function pdf(f?: File) {
    if (!f) return
    void run('正在本机读取 PDF 首页…', async () => {
      if (f.size > 32*1024*1024) throw Error('文件超过 32 MB，请直接输入题名或 DOI。')
      const info = await post<{title:string, dois:string[]}>('pdf', f)
      const choices = [...info.dois, info.title].filter(Boolean)
      setHint(choices)
      setResult(undefined)
      setQuery(choices[0] || '')
      input.current?.focus()
    })
  }
  function open(key: string, action='open', source: Source='OpenAlex') {
    void run(action === 'open' ? '正在查找引用这篇论文的研究…' : '正在更新 ' + source + '…', async () => {
      const data = await post<Report>('report', {key, source, action, email})
      setReport(data)
      if (action === 'open') navigate('report')
      await loadHistory()
    })
  }
  if (closed) return <p className="empty">本地服务已退出，可以关闭此页面。</p>
  const recent = (items: Recent[]) => items.map(h =>
    <button className="recent" key={h.key} onClick={() => open(h.key)}>
      <FileText size={18}/><span>{h.title}</span><small>{h.size} 篇</small><time>{date(h.updated)}</time>
    </button>)
  const target = report?.target
  const info = view === 'report' ? report : view === 'search' ? result : undefined
  return <div className={collapsed ? 'shell collapsed' : 'shell'}>
    <aside>
      <div className="brand">
        <img src={book} alt=""/>
        <b>OpenSci</b> Research
      </div>
      <button className="outline new" onClick={fresh}><Plus/>新建检索</button>
      <nav>
        <button className={view==='search'?'on':''} onClick={() => navigate('search')}><Search/>文献检索</button>
        <button className={view==='report'?'on':''} onClick={() => navigate('report')}><Network/>引文分析</button>
        <button className={view==='history'?'on':''} onClick={() => navigate('history')}><History/>检索记录</button>
      </nav>
      {history.length>0 && <div className="sidehistory">
        <h4>最近研究</h4>
        {history.slice(0,5).map(h => <button title={h.title} key={h.key} onClick={() => open(h.key)}>
          <FileText size={16}/><span>{h.title}</span></button>)}
      </div>}
      <div className="foot">
        <button onClick={() => show('数据源设置')}><Settings size={19}/>设置</button>
        <small>v0.6.0</small>
      </div>
    </aside>
    <main>
      <header><button aria-label="收起或展开导航" onClick={() => collapse(!collapsed)}><Menu/></button>
        <h3>{title}</h3><div className="status"><i/>本地运行</div>
        <button aria-label="使用帮助" onClick={() => show('使用帮助')}><CircleHelp size={21}/></button>
        <button aria-label="退出服务" onClick={() => show('退出服务')}><Power size={19}/></button>
      </header>
      <div className={'content ' + (home?'home':'')}>
        {view === 'search' && <>
          {home && <><Swarm/><h1>谁引用了这篇论文？</h1></>}
          <form className="query" onSubmit={e => {e.preventDefault();search(query)}}>
            <label><Search/><input ref={input} placeholder="输入论文标题、关键词或 DOI" aria-label="检索论文" autoFocus
              maxLength={500} value={query} onChange={e => setQuery(e.target.value)}/>
              {query && <button type="button" aria-label="清空" onClick={() => {setQuery('');input.current?.focus()}}><X size={18}/></button>}</label>
            <div className="tools">
              <input hidden ref={file} type="file" accept=".pdf,application/pdf" onChange={e => {pdf(e.target.files?.[0]);e.target.value=''}}/>
              <button className="attach" type="button" onClick={() => file.current?.click()}><Paperclip size={18}/>导入 PDF</button>
              <button className="primary" disabled={!query.trim() || !!busy}>检索 <ArrowRight size={18}/></button>
            </div>
          </form>
          {hint && <div className="hint">
            {hint.length ? '从 PDF 首页识别到以下候选项，请核对后检索。' : '未识别到题名或 DOI，请手动输入。'}
            {[...new Set(hint)].map(h => <button key={h} onClick={() => setQuery(h)}>{h}</button>)}
          </div>}
          {home && !hint && <div className="examples">试一试
            {['Particle swarm optimization', '10.1038/nature14539'].map(q =>
              <button key={q} onClick={() => search(q)}>{q}</button>)}</div>}
          {home && <p className="privacy">PDF 仅在本机读取。确认检索后，将向学术数据库发送输入框中的内容。</p>}
        </>}
        {error && <p role="alert" className="alert">{error}</p>}
        {info?.warnings.map(w => <div className="alert" key={w}>{w}</div>)}
        {busy && <div className="loading" role="status"><RefreshCw size={17}/>{busy}</div>}
        {view==='search' && result && <>
          <div className="row section"><span>{result.cached?'本地缓存':'本次检索'} · {date(result.updated)}</span>
            <button onClick={() => search(searched,true)}><RefreshCw size={16}/>重新联网检索</button></div>
          {result.works.length ? <Papers key={searched} works={result.works} select={open}/> :
            <p className="empty">{result.warnings.length?'本次未取得候选论文，请重试。':'未找到匹配论文，请检查题名或 DOI。'}</p>}
        </>}
        {(view==='history' || (home && history.length>0) || (view==='report' && !report)) &&
          <section className="history"><div className="row">
            <h3>{view==='history'?'本机保存的引文记录':'最近研究'}</h3>
            {home && <button onClick={() => navigate('history')}>查看全部<ArrowRight size={16}/></button>}</div>
            {history.length ? recent(home ? history.slice(0,3) : history) : <p className="empty">先选定一篇目标论文，再查看引用它的后续研究。<button onClick={fresh}>去检索</button></p>}
          </section>}
        {view==='report' && report && target && <>
          <div className="row back"><button onClick={() => navigate('search')}><ArrowLeft size={16}/>返回检索</button>
            {report.works.some(w=>w.evidence?.contexts.length) &&
              <button className="outline report-file" onClick={() => exportReport(target, report.works)}>导出报告 · HTML</button>}
          </div>
          <h2>{target.title}</h2><Meta work={target}/>
          <div className="links"><Original w={target}/><small>{target.sources.join(' · ')}</small>
            {target.notices?.filter(Boolean).map(d => <a key={d} href={'https://doi.org/'+d} target="_blank" rel="noreferrer">查看撤稿通知</a>)}
            {target.unpaywall != null && <small>Unpaywall · {target.unpaywall?'开放获取':'未标识开放获取'}</small>}
          </div>
          <div className="summary">
            <div><b>已收集施引论文</b><strong>{report.works.length.toLocaleString()} <span>篇</span></strong>
              <small>{report.cached?'本地记录':report.updated?'本次新增 '+report.added+' 篇':'尚未获取'}</small></div>
            <section>{sources.map(s => {
              const p = report.pages[s]
              return <div className="provider" key={s}><div title={p ? '最后查询于 ' + date(p.updated) : undefined}><b>{s==='OpenAlex OA'?'OpenAlex · 开放获取':s}</b>
                <small>{p ? '已查 '+p.page+' 批'+(p.total!=null?' · 来源共 '+p.total.toLocaleString()+' 篇':'') : '尚未获取'}</small></div>
                <button disabled={!!busy} onClick={() => open(target.key!, 'refresh', s)}>
                  {p ? <RefreshCw size={15}/> : <Plus size={16}/>}{p?'刷新':'查询'}</button>
                {p?.more && <button disabled={!!busy} onClick={() => open(target.key!, 'next', s)}>下一批<ArrowRight size={15}/></button>}
              </div>})}</section>
          </div>
          <p className="note">{report.updated && '更新于 '+date(report.updated)+' · '}已按论文去重。年份以来源记录为准，引用关系不代表支持或质疑。</p>
          {report.works.length ? <EvidenceBoard key={target.key} works={report.works} target={target.key!} busy={!!busy}
            replace={(w,value) => setReport(r => !r || r.target.key !== target.key ? r :
              {...r,works:r.works.map(item => item.key===w.key ? {...item,evidence:value} : item)})}/> :
            <p className="empty">{Object.keys(report.pages).length?'已查询的来源未返回施引论文。':'尚未成功取得引文数据，请重试或更换来源。'}</p>}
        </>}
      </div>
    </main>
    <dialog ref={dialog} onCancel={() => show('')}>
      <div className="row"><h3>{modal}</h3><button aria-label="关闭" onClick={() => show('')}><X size={19}/></button></div>
      {modal==='使用帮助' && <>
        <p>输入题名、关键词或 DOI，也可以从本地 PDF 提取候选项。核对题名、年份和作者后，点击“查看谁引用了它”。</p>
        <p>每个来源每批最多 50 篇。“下一批”继续获取，“刷新”重新查第一批并保留历史记录。列表底部的页码只翻阅已获取的论文。</p>
        <p>“查找引文”按批次获取开放全文，每条原文可查看前后最多各三句、进行人工复核或选择模型判读。合并引用不一定能明确归因。导出 HTML 会包含已定位原文、上下文及复核记录，分享前请检查内容。撤稿标记来自 OpenAlex 或 Crossref 的更新记录，缺少标记时仍需自行核对。</p>
      </>}
      {modal==='数据源设置' && <form onSubmit={e => {e.preventDefault();setEmail(String(new FormData(e.currentTarget).get('email') || '').trim());show('')}}>
        <p>题名和 DOI 检索使用 OpenAlex 与 Crossref。引文分析还可查询 Semantic Scholar、按被引量排序的 OpenAlex 开放获取子集及 Europe PMC 开放全文。</p>
        <label>Unpaywall 联系邮箱（可选）<input type="email" name="email" maxLength={254} placeholder="留空即关闭" defaultValue={email}/></label>
        <p>保存后，打开含 DOI 的引文报告会将邮箱与目标 DOI 发给 Unpaywall 核对开放获取状态。邮箱仅在当前页面有效。</p>
        <button className="primary">保存</button>
      </form>}
      {modal==='退出服务' && <><p>已获取的引文记录会保留在这台电脑上。</p>
        <button className="primary" onClick={() => {show('');void post('quit').then(() => close(true)).catch(e => setError(e.message))}}>确认退出</button></>}
    </dialog>
  </div>
}
createRoot(document.getElementById('root')!).render(<App/>)
