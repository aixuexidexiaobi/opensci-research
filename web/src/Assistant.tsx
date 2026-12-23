import { useEffect, useRef, useState } from 'react'
import { ArrowUp, BookOpen, FileText, Paperclip } from 'lucide-react'
import { post } from './api'
import type { Doc, GoRead, LibraryState } from './Library'
import { Swarm } from './Papers'

type Answer = {question:string,provider:string,created:number,answer:string,sources:{id:string,title:string,page:number,text:string,ocr?:boolean}[]}

export function Ask({lib,read,doc,page,selection='',newChat}:{lib:LibraryState,read:GoRead,doc?:Doc,page?:number,selection?:string,newChat?:()=>void}) {
  const [q,write]=useState('')
  const [source,provider]=useState('local')
  const [busy,wait]=useState(false)
  const [answer,setAnswer]=useState<Answer>()
  const [history,setHistory]=useState<Answer[]>([])
  const [scope,setScope]=useState('page')
  const [error,fail]=useState('')
  const file=useRef<HTMLInputElement>(null)
  const ids=doc?[doc.id]:lib.docs.filter(d=>d.count && (!lib.selected.length||lib.selected.includes(d.id))).slice(0,12).map(d=>d.id)
  const cloud=!['local','ollama'].includes(source)
  useEffect(()=>{if (!doc) void post<Answer[]>('conversations').then(setHistory).catch(e=>fail(e.message))},[doc?.id])
  useEffect(()=>{setScope(selection?'selection':'page')},[selection])
  async function submit(e:React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!ids.length) {fail('请先添加文本型 PDF，或在我的文献中选择已附加 PDF 的文献。');return}
    const form=new FormData(e.currentTarget)
    fail('');wait(true)
    try {
      const data=await post<Answer>('ask',{question:q,provider:source,ids,page:doc && scope!=='doc'?page:0,
        selection:scope==='selection'?selection:'',model:form.get('model')||'',secret:form.get('secret')||'',consent:form.has('consent')})
      setAnswer(data);setHistory([data,...history]);write('')
    } catch(e) {fail((e as Error).message)} finally {wait(false)}
  }
  return <div className={doc?'sideask':'askpage'}>
    {!doc && !answer && <><Swarm/><h1>今天想研究什么？</h1></>}
    {answer && <div className="answer">
      <div className="row"><h3>{answer.question}</h3>{!doc && <button onClick={()=>{setAnswer(undefined);newChat?.()}}>新问题</button>}</div>
      <p>{answer.answer}</p>
      <div className="row"><b>原文依据 · {answer.sources.length}</b><small>{answer.provider==='local'?'本地原文检索':answer.provider+' · 模型回答'}</small></div>
      {answer.sources.map((s,i)=><details key={i} open={i===0}><summary>[{i+1}] {s.title} · 第 {s.page} 页{s.ocr?' · OCR':''}</summary><blockquote>{s.text}</blockquote>
        <button onClick={()=>read(s.id,s.page)}>定位原文 ↗</button></details>)}
    </div>}
    {selection && <blockquote>{selection.slice(0,300)}</blockquote>}
    <form className="askform" onSubmit={submit}>
      <textarea placeholder={doc?'向这篇论文提问…':'输入研究问题，查找文献中的证据…'} value={q} onChange={e=>write(e.target.value)} maxLength={1200}/>
      <div className="tools wrap">
        {doc?<select aria-label="提问范围" value={scope} onChange={e=>setScope(e.target.value)}>{selection && <option value="selection">选中内容</option>}<option value="page">本页</option><option value="doc">全文</option></select>:
        <><input hidden ref={file} type="file" multiple accept=".pdf" onChange={async e=>{const fs=Array.from(e.target.files||[]);e.target.value='';wait(true);try{await lib.upload(fs);fail('')}finally{wait(false)}}}/>
          <button type="button" className="outline" disabled={!!lib.importing} onClick={()=>file.current?.click()}><Paperclip size={16}/>添加 PDF</button>
          <details className="pick"><summary><BookOpen size={16}/>{lib.project || '文献库'} · {ids.length} 篇</summary>
            <div><button type="button" onClick={()=>lib.select([])}>默认使用最近 12 篇 PDF</button>
            {lib.docs.filter(d=>d.count).map(d=><label key={d.id}><input type="checkbox" checked={lib.selected.includes(d.id)} onChange={()=>lib.toggle(d.id)}/>{d.title}</label>)}</div></details></>}
        <select aria-label="选择分析服务" value={source} onChange={e=>provider(e.target.value)}>
          <option value="local">原文检索</option><option value="ollama">Ollama</option><option value="deepseek">DeepSeek</option><option value="openai">OpenAI</option></select>
        <button className="primary" disabled={!q.trim()||busy||!!lib.importing} aria-label="提交问题">{busy?'处理中…':<ArrowUp size={19}/>}</button>
      </div>
      {source!=='local' && <div className="stack" key={source}>
        <input name="model" aria-label="模型名称" defaultValue={source==='ollama'?'qwen2.5:7b':source==='deepseek'?'deepseek-chat':'gpt-4.1-mini'}/>
        {cloud?<><input type="password" name="secret" placeholder="API Key，留空使用 Windows 凭据" autoComplete="off"/>
          <label className="check"><input type="checkbox" name="consent" required/>同意将问题、题名和相关原文片段发送给所选服务，可能产生费用。</label></>:<small>需运行本机 Ollama 服务并安装所选模型。</small>}
      </div>}
    </form>
    {error && <p className="alert" role="alert">{error}</p>}
    {!doc && !answer && <>
      <div className="examples">{['总结这些论文的主要研究目标','对比各篇的实验设置和主要结果','有哪些研究局限？'].map(s=><button key={s} onClick={()=>write(s)}>{s}</button>)}</div>
      <p className="privacy">可将 PDF 直接拖入窗口，自动加入文献库并选中。默认在本机检索原文。</p>
      {!!history.length && <div className="history"><h3>最近研究</h3>{history.map((a,i)=><button key={i} className="recent" onClick={()=>setAnswer(a)}><FileText size={17}/><span>{a.question}</span><time>{new Date(a.created*1000).toLocaleDateString()}</time></button>)}</div>}
    </>}
  </div>
}
