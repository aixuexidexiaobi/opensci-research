import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, Download, FileUp, RotateCcw } from 'lucide-react'
import { post } from './api'
import { Meta, Original, type Work } from './Papers'
import { decision, labels } from './EvidenceBoard'
import type { LibraryState, GoRead } from './Library'

function save(blob:Blob,name:string){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(blob);a.download=name;a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
type Cell = {page:number,text:string,ocr?:boolean}
type MatrixData = {fields:string[],columns:{id:string,cells:Record<string,Cell>}[]}
export function Matrix({lib,back,read}:{lib:LibraryState,back:()=>void,read:GoRead}){
  const [data,setData]=useState<MatrixData>()
  const [picked,pick]=useState<{id:string,field:string,cell:Cell}>()
  const [error,fail]=useState('')
  const ids=lib.selected
  const find=(id:string)=>lib.shelf.docs.find(d=>d.id===id)!
  useEffect(()=>{if(ids.length>1)void post<MatrixData>('matrix',{ids}).then(setData).catch(e=>fail(e.message))},[ids])
  async function exportFile(){
    const r=await fetch('/api/matrix/export',{method:'POST',headers:{'Content-Type':'application/json','X-OpenSci':'web'},body:JSON.stringify({ids})})
    if(!r.ok)throw Error('工作簿生成失败。')
    save(await r.blob(),'OpenSci-文献对比矩阵.xlsx')
  }
  return <>
    <button className="back" onClick={back}><ArrowLeft size={16}/>返回文献库</button>
    <div className="row wrap"><h2>文献对比矩阵　<small>已选 {ids.length} 篇</small></h2>
      <button className="primary" disabled={!data} onClick={()=>exportFile().catch(e=>fail(e.message))}><Download size={16}/>导出 Excel</button></div>
    <p className="note">按研究字段匹配本地原文，点击单元格查看页码和依据。缺少文本的文献会保留空项。</p>
    {error && <p className="alert">{error}</p>}
    {ids.length<2 && <p className="empty">请在文献库至少选择两篇论文。<button onClick={back}>选择文献</button></p>}
    {data && <div className="tablewrap"><table className="matrix"><thead><tr><th>对比维度</th>
      {data.columns.map(c=><th key={c.id}>{find(c.id).title}<small>{find(c.id).author}　{find(c.id).year}</small></th>)}</tr></thead>
      <tbody>{data.fields.map(field=><tr key={field}><th>{field}</th>{data.columns.map(c=>{
        const cell=c.cells[field]
        return <td key={c.id} className={picked?.id===c.id&&picked.field===field?'focus':''}>
          {cell?<button onClick={()=>pick({id:c.id,field,cell})}><span>{cell.text}</span><em>第 {cell.page} 页{cell.ocr?' · OCR':''} ↗</em></button>:<small>{find(c.id).count?'未识别到证据':'未附加 PDF'}</small>}
        </td>})}</tr>)}</tbody></table></div>}
    {picked && <blockquote className="proof"><div className="row"><b>原文依据 · {picked.field} · 第 {picked.cell.page} 页{picked.cell.ocr?' · OCR':''}</b>
      <button onClick={()=>read(picked.id,picked.cell.page)}>定位原文 ↗</button></div>
      <small>{find(picked.id).title}</small><p>{picked.cell.text}</p></blockquote>}
  </>
}

type Row = {text:string,status:string,reason?:string,doi?:string,title?:string,year?:number,sources?:string[],notices?:string[]}
export function RefCheck(){
  const [rows,setRows]=useState<Row[]>([])
  const [raw,write]=useState('')
  const [file,setFile]=useState<File>()
  const [busy,setBusy]=useState(false)
  const [error,fail]=useState('')
  const [filter,show]=useState('')
  const stop=useRef(false)
  const input=useRef<HTMLInputElement>(null)
  useEffect(()=>()=>{stop.current=true},[])
  async function check(resume=false) {
    stop.current=false;setBusy(true);fail('');show('')
    try{
      let current=rows
      if(!resume){
        const entries=await post<string[]>('references/parse',file||new File([raw],'refs.txt',{type:'text/plain'}))
        current=entries.map(text=>({text,status:'待检查'}));setRows(current)
      }
      for(const row of current) {
        if(stop.current)break
        if(row.status!=='待检查' && row.status!=='未匹配')continue
        const result=await post<Partial<Row>>('references/check',{text:row.text})
        setRows(r=>r.map(w=>w===row?{...row,...result}:w))
      }
    }catch(e){fail((e as Error).message)}
    finally{setBusy(false)}
  }
  function exportCSV(){
    const esc=(s:string)=>'"'+(/^\s*[=+@-]/.test(s)?"'":'')+s.replaceAll('"','""')+'"'
    const lines=rows.map(r=>[r.text,r.status,r.doi||'',r.title||'',String(r.year||''),r.reason||'',r.notices?.join(' ')||''].map(esc).join(','))
    save(new Blob(['\uFEFF原条目,检查状态,DOI,来源题名,年份,说明,撤稿通知 DOI\r\n'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'}),'OpenSci-参考文献检查.csv')
  }
  return <>
    <div className="row wrap"><h2>参考文献检查</h2>
      <button className="outline" disabled={!rows.length||busy} onClick={exportCSV}><Download size={17}/>导出报告</button></div>
    <p className="note">本机提取文末列表，核对时向 Crossref、OpenAlex 发送 DOI。缺少 DOI 时会发送该条参考文献信息检索题名。每次最多 300 条。</p>
    <input hidden ref={input} type="file" accept=".pdf,.docx" onChange={e=>{setFile(e.target.files?.[0]);setRows([]);e.target.value=''}}/>
    {!file && !rows.length && <textarea className="refsinput" placeholder="粘贴参考文献或 DOI，每行一条。也可以选择 PDF 或 DOCX 稿件。" rows={5} value={raw} onChange={e=>write(e.target.value)}/>}
    <div className="batchbar">
      <button disabled={busy} onClick={()=>input.current?.click()}><FileUp size={17}/>{file?'更换稿件':'选择稿件'}</button>
      <span>{file?.name}</span>
      {!!(file||rows.length) && <button disabled={busy} onClick={()=>{setRows([]);setFile(undefined);show('')}}>重新输入</button>}
      {busy?<button onClick={()=>{stop.current=true}}>停止检查</button>:<button className="primary" disabled={!file&&!raw.trim()} onClick={()=>check(false)}>开始检查</button>}
      {!!rows.length && !busy && rows.some(w=>['待检查','未匹配'].includes(w.status)) && <button onClick={()=>check(true)}>继续或重试</button>}
    </div>
    {error&&<p className="alert">{error}</p>}
    {!!rows.length && <>
      <div className="checks">{['','已核对','已撤稿','信息不符','未匹配','待检查'].map(s=>
        <button className={s===filter?'current':''} key={s} onClick={()=>show(s)}>{s||'参考文献'}<strong>{rows.filter(r=>!s||r.status===s).length}</strong></button>)}</div>
      <p className="note">撤稿与撤回标记以当前来源为准。未发现标记不代表已经排除全部风险。可展开查看来源和核对依据。</p>
      {rows.map((r,i)=>filter&&r.status!==filter?null:<details key={i} className="refrow">
        <summary><span>{i+1}</span><b>{r.text}</b><span className={'tag '+(r.status==='已撤稿'?'warn':r.status==='已核对'?'':'caution')}>{r.status}</span></summary>
        <p>{r.title}　{r.year}　{r.sources?.join(' · ')}</p>
        {r.doi && <a href={'https://doi.org/'+r.doi} target="_blank" rel="noreferrer">{r.doi} ↗</a>}
        <p>{r.reason}</p>{r.notices?.filter(Boolean).map(n=><a key={n} href={'https://doi.org/'+n} target="_blank" rel="noreferrer">查阅撤稿通知 ↗</a>)}
      </details>)}
    </>}
  </>
}

type Bibliography={total:number,works:Work[],next:number|null}
export function Connections({target,works,search,collect}:{target:Work,works:Work[],search:(q:string)=>void,collect:(w:Work)=>void}) {
  const [data,setData]=useState<Bibliography>()
  const [error,fail]=useState('')
  const [focus,pick]=useState(target)
  const [kind,choose]=useState('')
  const [page,turn]=useState(0)
  const [zoom,scale]=useState(1)
  const area=useRef<HTMLDivElement>(null)
  const [loading,setLoading]=useState(false)
  async function load(offset=0){
    fail('');setLoading(true)
    try {
      const batch=await post<Bibliography>('library/references',{key:target.key,offset})
      const previous=offset && data?data.works:[]
      const combined=new Map([...previous,...batch.works].map(w=>[w.key,w]))
      setData({...batch,works:Array.from(combined.values())})
      if(previous.length && combined.size>previous.length)turn(Math.floor(previous.length/6))
    }catch(e){fail((e as Error).message)}
    finally{setLoading(false)}
  }
  useEffect(()=>{void load()},[target.key])
  const incoming=works.filter(w=>!kind || (kind==='pending'&&!w.evidence?.contexts.length) || w.evidence?.contexts.some(c=>decision(c)===kind))
  const left=data?.works||[]
  const color=(w:Work)=>{
    const verdict=w.evidence?.contexts.map(decision)||[]
    return verdict.includes('contrast')?'#eb765e':verdict.includes('support')?'#09977d':verdict.includes('mention')?'#4888ce':'#8ca5be'
  }
  const columns=[left.slice(page*6,page*6+6),incoming.slice(page*6,page*6+6)]
  const pages=Math.ceil(Math.max(left.length,incoming.length)/6)
  function reset(){pick(target);turn(0);choose('');scale(1)}
  return <div ref={area} className="connections">
    <div className="row wrap"><h3>引用关系网络</h3><div className="links">
      <select aria-label="施引立场" value={kind} onChange={e=>{choose(e.target.value);turn(0);pick(target)}}><option value="">全部施引类型</option>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
      <button onClick={reset}><RotateCcw size={15}/>重置视图</button>
      <button onClick={()=>document.fullscreenElement?document.exitFullscreen():area.current?.requestFullscreen()}>切换全屏</button></div></div>
    <div className="row wrap graph-note"><small>左侧是目标论文引用的文献，右侧是引用它的论文。节点颜色仅反映人工和模型判读。</small>
      {loading?<small role="status">正在加载参考文献…</small>:data?.next!=null &&
        <button className="outline" onClick={()=>load(data.next!)}>加载更多参考文献</button>}</div>
    {error && <p className="alert">{error} <button disabled={loading} onClick={()=>load(data?.next||0)}>重试</button></p>}
    {data && data.next===null && left.length<data.total && <small>来源共列出 {data.total} 个标识，可查到 {left.length} 篇题录。</small>}
    <div className="network">
      <section><div className="row"><b>参考文献 {left.length} / {data?.total??'…'}</b><b>目标论文</b><b>施引论文 {incoming.length}</b></div>
        <div className="diagram"><svg viewBox="0 0 760 490" style={{width:zoom*100+'%'}} role="group" aria-label="一层引用网络">
          {columns.flatMap((col,j)=>col.map((w,i)=>{
            const y=245+(i-(col.length-1)/2)*78
            const x=j?560:200
            return <g key={j+'-'+w.key}>
              <path d={'M380 245 C '+(j?475:285)+' 245 '+(j?440:320)+' '+y+' '+x+' '+y} stroke={color(w)} strokeWidth="1.7" opacity=".64" fill="none"/>
              <g role="button" tabIndex={0} aria-label={w.title} onClick={()=>pick(w)} onKeyDown={e=>{if(e.key==='Enter')pick(w)}}><title>{w.title}</title>
                <circle cx={x} cy={y} r={focus===w?15:11} fill={color(w)} stroke={focus===w?'#204e5b':'white'} strokeWidth="2"/>
                <text x={x+(j?22:-22)} y={y-4} fontSize="14" textAnchor={j?'start':'end'}>{(w.authors[0]||w.title).slice(0,17)}</text>
                <text x={x+(j?22:-22)} y={y+16} fontSize="13" fill="#56717c" textAnchor={j?'start':'end'}>{w.year||''}</text>
              </g></g> }))}
          <g onClick={()=>pick(target)}><circle cx="380" cy="245" r="55" fill="#d5f7ee"/><circle cx="380" cy="245" r="45" fill="#008877"/>
            <text x="380" y="243" fill="white" textAnchor="middle" fontSize="14">目标论文</text>
            <text x="380" y="262" fill="white" textAnchor="middle" fontSize="13">{target.year}</text></g>
        </svg></div>
        <div className="pager"><button disabled={page===0} onClick={()=>turn(page-1)}>‹</button>第 {page+1} / {Math.max(pages,1)} 页<button disabled={page+1>=pages} onClick={()=>turn(page+1)}>›</button>
          <input type="range" aria-label="缩放网络" min={1} max={2} step={.1} value={zoom} onChange={e=>scale(+e.target.value)}/></div>
      </section>
      <div className="inspector"><span className="tag">{focus===target?'目标论文':left.includes(focus)?'参考文献':'施引论文'}</span>
        <h3 className="docname">{focus.title}</h3><Meta work={focus}/><div className="links"><Original w={focus}/></div>
        {focus.evidence?.contexts.map(c=><blockquote key={c.id}>{labels[decision(c)]}　{c.sentence}</blockquote>)}
        <div className="stack"><button className="primary" onClick={()=>search(focus.doi||focus.title)}>以此文献检索</button>
          {!left.includes(focus) && <button className="outline" onClick={()=>collect(focus)}>加入文献库</button>}</div></div>
    </div>
  </div>
}
