import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, Check, ChevronDown, FileSearch, FileUp, Pencil, Search, Sparkles, X } from 'lucide-react'
import { Meta, Papers, type Work } from './Papers'
import { post } from './api'
import type { Doc, GoRead } from './Library'

export const labels = {support:'支持', contrast:'质疑', mention:'提及', uncertain:'不确定', pending:'待判定'}
type Stance = keyof typeof labels
export const kinds = Object.keys(labels) as Stance[]
type Review = {stance: Stance, reason: string}
type Citation = {
  id: string, section: string, page?: number, paragraph?: number, marker: string,
  sentence: string, before: string[], after: string[], reference: string, method: string, grouped: boolean,
  hint: Review & {cue?:string}, manual?: Review, ai?: Review & {provider: string, model: string, quote: string, purpose: string}
}
const states = {matched:'已定位', unmatched:'有全文 · 未定位', unavailable:'无可用全文', failed:'获取或核验失败'}
export type Evidence = {
  local?:boolean, doc_id?:string, status: keyof typeof states, url?: string, format?: string, reason?: string, contexts: Citation[]
}
type Hit = {work: Work, ctx: Citation}
export function decision(c: Citation): Stance { return c.manual?.stance || c.ai?.stance || 'pending' }

function Supplement({work,target,docs,close,save}:{work:Work,target:string,docs:Doc[],close:()=>void,save:(ev:Evidence)=>void}) {
  const dialog=useRef<HTMLDialogElement>(null)
  const [file,pick]=useState<File>()
  const [doc,select]=useState('')
  const [busy,wait]=useState(false)
  const [error,fail]=useState('')
  const local=docs.filter(d=>d.count)
  useEffect(()=>{dialog.current?.showModal()},[])
  async function extract() {
    if(!doc && !file)return
    wait(true);fail('')
    try {
      if(file && file.size>32*1024*1024)throw Error('请选择不超过 32 MB 的 PDF。')
      const params=new URLSearchParams({key:target,citing:work.key!,doc_id:doc})
      const result=await post<Evidence>('extract/pdf?'+params,file||{})
      save(result)
    } catch(e){fail((e as Error).message);wait(false)}
  }
  return <dialog ref={dialog} className="supply" onCancel={e=>busy?e.preventDefault():close()}>
    <div className="row"><h3>补充施引论文全文</h3><button disabled={busy} aria-label="关闭" onClick={close}><X size={19}/></button></div>
    <p>请选择下面这篇引用了目标研究的论文。</p>
    <strong>{work.title}</strong><Meta work={work}/>
    {work.doi && <small>DOI　{work.doi}</small>}
    <div className="stack">
      {!!local.length && <label>从我的文献选择<select aria-label="选择库内施引论文" disabled={busy} value={doc} onChange={e=>{select(e.target.value);pick(undefined);fail('')}}>
        <option value="">使用电脑上的文件</option>
        {local.map(d=><option key={d.id} value={d.id}>{d.title}</option>)}
      </select></label>}
      {!doc && <input type="file" aria-label="施引论文 PDF" accept=".pdf,application/pdf" disabled={busy} onChange={e=>{pick(e.target.files?.[0]);fail('')}}/>}
      <small>仅在本机核对题名、DOI、文末条目和正文引用。直接选择文件仅保存匹配片段。扫描件请先在文献库精读页完成 OCR，再从库中选择。</small>
      {error && <div role="alert" className="alert">{error}</div>}
      <button className="primary" disabled={busy||(!file&&!doc)} onClick={extract}>{busy?'正在核验全文…':'核验并提取引文'}</button>
    </div>
  </dialog>
}

const hintLabels={support:'支持线索',contrast:'质疑线索',mention:'提及线索',uncertain:'待核实',pending:'未筛查'}

function ReviewDialog({hit, target, update, dismiss, mode, batch}: {
  hit: Hit, batch?: Hit[], target: string, update: (w: Work, data: Evidence) => void, dismiss: () => void, mode: string
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const {ctx} = hit
  const [provider, setProvider] = useState('ollama')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(0)
  const queue = batch || [hit]
  const [error, setError] = useState('')
  const ai = mode === 'ai'
  useEffect(() => { ref.current?.showModal() }, [])
  async function save(form: FormData, clear: boolean) {
    const fields = clear ? {stance:''} : ai ? {
      provider, model:form.get('model'), secret:form.get('secret') || '', consent:form.has('consent')
    } : {stance:form.get('stance'), reason:form.get('reason')}
    setBusy(true)
    setError('')
    try {
      for (let index = done; index < queue.length; index++) {
        const item = queue[index]
        const data = await post<Evidence>(ai?'analyze':'review', {key:target,citing:item.work.key,cid:item.ctx.id,...fields})
        update(item.work, data)
        setDone(index + 1)
      }
      dismiss()
    } catch (e) { setError((e as Error).message); setBusy(false) }
  }
  return <dialog ref={ref} className="judge" onCancel={e => {if (busy) e.preventDefault(); else dismiss()}}>
    <div className="row"><h3>{ai?'AI 判读':'人工复核'}</h3><button disabled={busy} onClick={dismiss} aria-label="关闭"><X size={19}/></button></div>
    {batch ? <><p>本批共 {queue.length} 条待判定引文。逐条调用模型，已成功的结果会立即保存在本机。</p>
      <details><summary>查看本批原文</summary>{queue.map(h=><blockquote key={h.ctx.id}>{h.ctx.sentence}</blockquote>)}</details></> :
      <blockquote>{ctx.sentence}</blockquote>}
    {!batch && !ctx.ai && <small>本机初筛 · {hintLabels[ctx.hint.stance]}　{ctx.hint.reason}</small>}
    <form onSubmit={e => {e.preventDefault();void save(new FormData(e.currentTarget),false)}}>
      {ai ? <>
        <label>分析服务<select value={provider} onChange={e => setProvider(e.target.value)}>
          <option value="ollama">Ollama · 本机</option><option value="deepseek">DeepSeek · 云端</option><option value="openai">OpenAI · 云端</option>
        </select></label>
        <label>模型名称<input key={provider} name="model" maxLength={120} defaultValue={provider==='ollama'?'qwen2.5:7b':provider==='deepseek'?'deepseek-chat':'gpt-4.1-mini'}/></label>
        {provider === 'ollama' ? <p>仅连接本机 11434 端口，请先启动 Ollama 并安装指定模型。</p> :
          <><label>API Key<input name="secret" key={provider+'-key'} type="password" maxLength={600} autoComplete="off" placeholder="留空使用 Windows 中已保存的对应密钥"/></label>
            <label className="check"><input type="checkbox" name="consent" required key={'consent'+provider}/>同意发送这 {queue.length} 条引文的论文题名、引用句和前后文给所选云服务，可能产生费用。输入的密钥仅用于本次分析。</label></>}
      </> : <>
        <label>引用立场<select name="stance" defaultValue={ctx.manual?.stance || ctx.ai?.stance || 'uncertain'}>
          {kinds.slice(0,4).map(k => <option key={k} value={k}>{labels[k]}</option>)}
        </select></label>
        <label>判断依据<textarea name="reason" rows={3} maxLength={500} defaultValue={ctx.manual?.reason} placeholder="记录支持、质疑或仅作背景引用的依据"/></label>
        <p>人工复核优先于 AI 结果。撤销后恢复原有模型判断或待判定状态。</p>
      </>}
      {error && <p className="alert" role="alert">{error}</p>}
      <div className="row"><button className="primary" disabled={busy}>{busy?'正在处理 '+(done+1)+' / '+queue.length:ai?batch?'开始批量判读':'分析这一条':'保存复核'}</button>
        {ctx.manual && !ai && <button type="button" disabled={busy} onClick={() => save(new FormData(),true)}>撤销复核</button>}</div>
    </form>
  </dialog>
}

function Quote({hit, edit, read}: {hit:Hit, read:GoRead, edit:(mode: string) => void}) {
  const {work, ctx:c} = hit
  const hint=decision(c)==='pending'
  const kind = hint?c.hint.stance:decision(c)
  const index = c.marker ? c.sentence.indexOf(c.marker) : -1
  const url = work.evidence?.url
  return <article className="quote">
    <div className="verdict"><b className={'pill '+kind}>{kind==='support' && <Check size={15}/>}{(hint?hintLabels:labels)[kind]}</b>
      <small>{c.manual?'人工复核':c.ai?'AI 结果':'本机初筛'}</small></div>
    <section><h3>{work.title}</h3><Meta work={work}/>
      <div className="links"><span>{c.section} · {c.page?'PDF 第 '+c.page+' 页':'正文第 '+c.paragraph+' 段'}</span>
        <small>{c.method}</small>{c.grouped && <b className="tag caution">合并引用 · 需核实归属</b>}
        {work.evidence?.local && <small>本机补充</small>}
        {work.evidence?.doc_id && <button onClick={()=>read(work.evidence!.doc_id!,c.page)}>定位库内原文 ↗</button>}
        {url && <a target="_blank" rel="noreferrer" href={url+(c.page?'#page='+c.page:'')}>查看原文<ArrowUpRight size={16}/></a>}
      </div>
      <blockquote>{index < 0 ? c.sentence : <>{c.sentence.slice(0,index)}<mark>{c.marker}</mark>{c.sentence.slice(index+c.marker.length)}</>}</blockquote>
      {c.method.includes('OCR') && <small>涉及 OCR 识别，请与原扫描页核实。</small>}
      {hint && <p className="cue">{c.hint.cue && <b>“{c.hint.cue}”　</b>}{c.hint.reason}</p>}
      <details><summary><ChevronDown size={16}/>上下文与匹配依据</summary>
        <p>{c.before.join(' ')} <strong>{c.sentence}</strong> {c.after.join(' ')}</p>
        <small>文末匹配条目</small><p>{c.reference}</p>
      </details>
      {c.manual?.reason && <div className="verbatim"><b>复核依据</b>　{c.manual.reason}</div>}
      {c.ai && <div className="verbatim">
        <b>{c.ai.model} · {labels[c.ai.stance]} · {c.ai.purpose}</b><p>{c.ai.reason}</p><small>原文证据　{c.ai.quote}</small>
      </div>}
      <div className="links"><button onClick={() => edit('review')}><Pencil size={15}/>人工复核</button>
        <button onClick={() => edit('ai')}><Sparkles size={15}/>AI 判读</button></div>
    </section>
  </article>
}

export function EvidenceBoard({works,target,busy,replace,collect,docs,read}:{
  docs:Doc[], read:GoRead,
  works: Work[], target:string, busy:boolean, collect:(w:Work)=>void, replace:(w:Work, value:Evidence)=>void
}) {
  const [tab, setTab] = useState(works.some(w=>w.evidence?.contexts.length)?'quotes':'works')
  const [supplement,supply]=useState<Work>()
  const [query,setQuery]=useState('')
  const [screen,setScreen]=useState(!works.some(w=>w.evidence?.contexts.some(c=>decision(c)!=='pending')))
  const [filter, setFilter] = useState('')
  const [status, setStatus] = useState('')
  const [progress, setProgress] = useState('')
  const [error, setError] = useState('')
  const [editing, setEditing] = useState<{hit:Hit, mode:string, batch?: Hit[]}>()
  const [take, setTake] = useState(10)
  const cancel = useRef(false)
  useEffect(() => () => {cancel.current=true}, [])
  const checked = works.filter(w => w.evidence)
  const full = checked.filter(w => w.evidence?.format)
  const matched = full.filter(w => w.evidence?.contexts.length)
  const hits = matched.flatMap(work => work.evidence!.contexts.map(ctx => ({ctx, work})))
  const unreviewed = hits.filter(h=>decision(h.ctx)==='pending')
  const categories = kinds.slice(0,4)
  const classify = (c:Citation)=>screen?c.hint.stance:decision(c)
  const term=query.trim().toLowerCase()
  const rows = (screen?unreviewed:hits.filter(h=>decision(h.ctx)!=='pending')).filter(({ctx,work})=>
    !term || [ctx.sentence,work.title,work.doi,...work.authors].join(' ').toLowerCase().includes(term))
  const shown = rows.filter(h => !filter || classify(h.ctx)===filter)
  const pending = screen?shown.slice(0,5):[]
  function switchView(next:boolean) {setScreen(next);setFilter('');setTake(10)}
  function showQuotes(){setTab('quotes');setQuery('');switchView(true)}
  const eligible = works.filter(w => !w.evidence).sort((a,b) => rank(b)-rank(a))
  function rank(w: Work) {return w.pmcid ? 3 : w.has_pdf ? 2 : w.free ? 1 : 0}
  async function extract(list:Work[]) {
    cancel.current = false
    setError('')
    let count = 0
    for (const work of list) {
      if (cancel.current) break
      setProgress('正在查找全文 '+(++count)+' / '+list.length)
      try {
        const value = await post<Evidence>('extract',{key:target,citing:work.key,retry:!!work.evidence})
        if (value.contexts.length && !cancel.current) showQuotes()
        replace(work,value)
      } catch (e) {setError((e as Error).message); break}
    }
    setProgress('')
  }
  const inactive = busy || !!progress
  function action(w: Work) {
    const ev=w.evidence
    return <div className="extract"><button onClick={()=>collect(w)}>加入文献库</button>
      {ev && <small>{states[ev.status]} {ev.reason} {ev.contexts.length ? ev.contexts.length+' 条' : ''}</small>}
      {ev?.url && <a href={ev.url} target="_blank" rel="noreferrer">全文<ArrowUpRight size={15}/></a>}
      {!ev?.contexts.length && <button disabled={inactive} onClick={()=>supply(w)}><FileUp size={15}/>补充施引 PDF</button>}
      {!ev?.contexts.length && <button disabled={inactive} onClick={() => extract([w])}><FileSearch size={15}/>{ev?'重新查找':'查找引文'}</button>}
    </div>
  }
  return <>
    <div className="row scan">
      <div><b>已检查 {checked.length} / {works.length} 篇</b>　已读全文 {full.length} 篇　已定位 {matched.length} 篇
        <small>优先查找开放全文。如有施引论文全文，可在“施引论文”列表补充 PDF。</small>
      </div>
      {progress ? <button className="outline" onClick={() => {cancel.current=true;setProgress('完成当前项后停止')}}>{progress} · 停止</button> :
        <button className="primary" disabled={inactive || !eligible.length} onClick={() => extract(eligible.slice(0,5))}>
          <FileSearch size={17}/>{eligible.length?'查找引文 · '+Math.min(5,eligible.length)+' 篇':'已全部检查'}</button>}
    </div>
    {error && <p className="alert" role="alert">{error}</p>}
    <div className="tabs">
      <button className={tab==='quotes'?'chosen':''} onClick={() => setTab('quotes')}>引文原文 {hits.length}</button>
      <button className={tab==='works'?'chosen':''} onClick={() => setTab('works')}>施引论文 {works.length}</button>
      {tab==='quotes' && !!pending.length && <button className="batch" disabled={inactive}
        onClick={()=>setEditing({hit:pending[0],batch:pending,mode:'ai'})}><Sparkles size={16}/>批量判读 · {pending.length} 条</button>}
    </div>
    {tab==='quotes' ? <>
      {!!hits.length && <>
        <div className="triage">
          <div className="row wrap"><div className="switcher">
            <button aria-pressed={!screen} onClick={()=>switchView(false)}>判读结果 · {hits.length-unreviewed.length}</button>
            <button aria-pressed={screen} onClick={()=>switchView(true)}>本机初筛 · {unreviewed.length}</button>
          </div><label className="find"><Search size={16}/><input aria-label="搜索引文原句或施引论文" placeholder="搜索原句、题名或作者" value={query}
             onChange={e=>{setQuery(e.target.value);setTake(10)}}/></label></div>
          <p>{screen?'仅筛选尚未判读的引文。按原句措辞提示线索，合并引用和模糊表述留待核实。初筛不计入判读统计。':
            summary(hits.map(h=>h.ctx),matched.length,works.length)}</p>
          {!!rows.length && <svg className="distribution" preserveAspectRatio="none" viewBox="0 0 1000 8" role="img" aria-label={screen?'本机初筛分布':'引文立场分布'}>
            {categories.map((k,i)=><rect key={k} className={k} x={1000*rows.filter(h=>categories.indexOf(classify(h.ctx))<i).length/rows.length}
              width={1000*rows.filter(h=>classify(h.ctx)===k).length/rows.length} height="8"/>)}
          </svg>}
          <div className="row counters">
            <button className={!filter?'current':''} onClick={()=>{setFilter('');setTake(10)}}>全部 {rows.length}</button>
            {categories.map(k=><button key={k} className={'pill '+k+(filter===k?' current':'')} onClick={()=>{setFilter(k);setTake(10)}}>
              {(screen?hintLabels:labels)[k]} {rows.filter(h=>classify(h.ctx)===k).length}</button>)}
          </div>
        </div>
        <div className="row subset"><small>当前显示 {new Set(shown.map(h=>h.work.key)).size} 篇施引论文中的 {shown.length} 条引文</small>
          {query && <button onClick={()=>setQuery('')}>清除搜索</button>}</div>
      </>}
      {shown.slice(0,take).map(h=><Quote read={read} key={h.ctx.id} hit={h} edit={mode=>setEditing({hit:h,mode})}/>)}
      {shown.length>take && <button className="outline more" onClick={() => setTake(take+10)}>显示更多引文</button>}
      {!shown.length && <p className="empty">{hits.length?(query||filter?'没有符合条件的引文。':screen?'所有已定位引文均已判读。':'尚无人工或模型判读。切换到“本机初筛”查看原句和线索。'):'点击“查找引文”从公开全文定位原文，或在施引论文中选择单篇。'}</p>}
    </> : <>
      <div className="coverage"><select aria-label="全文检查状态" value={status} onChange={e=>setStatus(e.target.value)}>
        <option value="">全部检查状态</option><option value="new">待检查 {eligible.length}</option>
        {Object.entries(states).map(([key,label])=><option value={key} key={key}>{label} {checked.filter(w=>w.evidence?.status===key).length}</option>)}
      </select></div>
      <Papers key={status} works={works.filter(w=>!status || (w.evidence?.status || 'new')===status)} action={action}/>
    </>}
    {supplement && <Supplement work={supplement} target={target} docs={docs} close={()=>supply(undefined)} save={ev=>{
      replace(supplement,ev);supply(undefined);showQuotes();setQuery(supplement.doi||supplement.title)
    }}/>}
    {editing && <ReviewDialog {...editing} target={target} update={(work,ev)=>{
      replace(work,ev)
      switchView(ev.contexts.some(c=>c.id===editing.hit.ctx.id && decision(c)==='pending'))
    }} dismiss={()=>setEditing(undefined)}/>}
  </>
}

function summary(cs:Citation[],covered:number,total:number) {
  const count=(k:Stance)=>cs.filter(c=>decision(c)===k).length
  const support=count('support'),contrast=count('contrast')
  const detail=support&&contrast?'支持与质疑证据并存，请对比研究条件。':support?'已发现支持证据，仍需核对适用条件。':contrast?'已发现质疑证据，建议优先核查方法与复现条件。':'目前没有已判定的支持或质疑证据。'
  return '已定位 '+covered+' / '+total+' 篇，'+cs.length+' 条中人工复核 '+cs.filter(c=>c.manual).length+' 条。'+detail+'未判定或未获取的文献不代表研究共识。'
}
