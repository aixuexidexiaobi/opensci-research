import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Bookmark, BookOpen, FileText, FolderPlus, Plus, Search, Table2 } from 'lucide-react'
import { post } from './api'
import type { Work } from './Papers'

export type Mark = {page:number,text:string,rects:number[][]}
export type Doc = {id:string,title:string,author:string,doi:string,year:string,project:string,tags:string,note:string,
  count:number,starred:boolean,last:number,page:number,marks:Mark[],ocr?:Record<number,string>,key?:string,candidates:string[]}
export type Shelf = {docs:Doc[],projects:string[]}
export type GoRead = (id:string,page?:number)=>void
export type Edit = (d:Doc,patch:Partial<Doc>)=>Promise<void>

export function useShelf(notify:(msg:string)=>void,fail:(text:string)=>void) {
  const [shelf,setShelf] = useState<Shelf>({docs:[],projects:[]})
  const drafts=useRef(new Map<string,string>())
  const [project,setProject] = useState('')
  const [selected,select] = useState<string[]>([])
  const [active,focus] = useState('')
  const reload = () => post<Shelf>('library/list').then(setShelf)
  useEffect(()=>{void reload().catch(e=>fail(e.message))},[])
  async function edit(d:Doc, patch:Partial<Doc>) {
    const data=await post<Doc>('library/edit',{id:d.id,...patch})
    setShelf(s=>({...s,docs:s.docs.map(w=>w.id===data.id?data:w)}))
  }
  async function addProject(name:string) {
    const data=await post<Shelf>('library/project',{name})
    setShelf(data); setProject(name.trim()); select([]);focus('')
  }
  async function collect(w: Work,report='') {
    try {
      const result=await post<{doc:Doc,duplicated:boolean}>('library/collect',{key:w.key,report,project})
      await reload()
      notify(result.duplicated?'已在文献库中':'已加入我的文献')
      focus(result.doc.id)
    } catch(e) {fail((e as Error).message)}
  }
  const [importing,setImporting]=useState('')
  async function upload(files:File[], attach='', activate=true) {
    if(!files.length || importing)return
    const ids=new Set<string>()
    const errors:string[]=[]
    let added=0, duplicates=0
    notify('');fail('')
    try {
      for(const [i,f] of files.entries()) {
        setImporting('正在导入 PDF · '+(i+1)+' / '+files.length)
        try {
          if(!/\.pdf$/i.test(f.name) && f.type!=='application/pdf')throw Error('仅支持 PDF 文件')
          if(f.size>32*1024*1024)throw Error('文件超过 32 MB')
          const params=new URLSearchParams({name:f.name,project,attach})
          const r=await post<{doc:Doc,duplicated:boolean}>('library/import?'+params,f)
          if(!project || r.doc.project===project)ids.add(r.doc.id)
          if(r.duplicated)duplicates++
          else added++
        }catch(e){errors.push(f.name+' · '+(e as Error).message)}
      }
      if(added || duplicates)await reload()
      if(activate && ids.size){
        const chosen=[...ids].slice(0,12)
        focus(chosen[0]);select(chosen)
      }
      const summary=[
        added && (attach?'已附加 PDF':'已导入 '+added+' 篇'),
        duplicates && ('已跳过 '+duplicates+' 份重复 PDF'),
        errors.length && (errors.length===1?errors[0]:errors.length+' 份未导入'),
        activate && ids.size>12 && '已选中前 12 篇',
      ].filter(Boolean)
      notify(summary.join('　·　'))
      if(errors.length)fail(errors.join('　'))
    }catch(e){fail((e as Error).message)}
    finally{setImporting('')}
  }
  const docs=shelf.docs.filter(d=>!project || d.project===project)
  function toggle(id:string) {
    if (selected.includes(id)) select(selected.filter(k=>k!==id))
    else if (selected.length<12) select([...selected,id])
    else notify('每次最多选择 12 篇')
  }
  return {shelf,reload,drafts,project,setProject,selected,select,active,focus,edit,addProject,collect,upload,importing,docs,toggle,fail,notify}
}
export type LibraryState = ReturnType<typeof useShelf>

function Inspector({d,lib,read,search}:{d:Doc,lib:LibraryState,read:GoRead,search:(q:string)=>void}) {
  const [editing,setEditing]=useState(false)
  const file=useRef<HTMLInputElement>(null)
  return <div className="inspector">
    <div className="row"><h3>文献详情</h3><button onClick={()=>setEditing(!editing)}>{editing?'取消编辑':'编辑信息'}</button></div>
    {editing?<form className="stack" onSubmit={async e=>{
      e.preventDefault()
      const data=Object.fromEntries(new FormData(e.currentTarget))
      try {await lib.edit(d,data);setEditing(false)} catch(e){lib.fail((e as Error).message)}
    }}>
      <label>题名<textarea name="title" defaultValue={d.title} required maxLength={500}/></label>
      <label>作者<input name="author" defaultValue={d.author} maxLength={500}/></label>
      <label>年份<input name="year" defaultValue={d.year} maxLength={12}/></label>
      <label>DOI<input name="doi" defaultValue={d.doi} list="doi-options"/><datalist id="doi-options">{d.candidates.map(c=><option key={c}>{c}</option>)}</datalist></label>
      <label>标签<input name="tags" defaultValue={d.tags} placeholder="用逗号分隔"/></label>
      <label>项目<select name="project" defaultValue={d.project}><option value="">未分组</option>{lib.shelf.projects.map(p=><option key={p}>{p}</option>)}</select></label>
      <button className="primary">保存信息</button>
    </form>:<>
      <h3 className="docname">{d.title}</h3><p>{d.author}{d.year && '　·　'+d.year}</p>
      {d.doi && <a href={'https://doi.org/'+d.doi} target="_blank" rel="noreferrer">{d.doi}</a>}
      {!d.doi && d.candidates.length>0 && <div className="hint">首页候选 DOI，确认后可用于引文分析{d.candidates.map(c=><button key={c} onClick={()=>lib.edit(d,{doi:c}).catch(e=>lib.fail(e.message))}>{c}</button>)}</div>}
      <div className="meta">{d.project && <b className="tag">{d.project}</b>}{d.tags.split(/[,，]/).filter(Boolean).map((t,i)=><b className="tag" key={i}>{t}</b>)}</div>
      <div className="stack">
        {d.count ? <button className="primary" onClick={()=>read(d.id)}><BookOpen size={17}/>{d.last?'继续阅读 · 第 '+d.page+' 页':'阅读 PDF · '+d.count+' 页'}</button> :
          <button className="outline" disabled={!!lib.importing} onClick={()=>file.current?.click()}>附加本地 PDF</button>}
        <input ref={file} hidden type="file" accept=".pdf" onChange={e=>{void lib.upload(Array.from(e.target.files||[]),d.id);e.target.value=''}}/>
        <button onClick={()=>search(d.doi || d.title)}>检索施引论文 <ArrowRight size={16}/></button>
      </div>
      <Notes doc={d} lib={lib}/>
      <small>已保存 {d.marks.length} 处高亮</small>
    </>}
  </div>
}

export function Notes({doc,lib}:{doc:Doc,lib:LibraryState}) {
  const drafts=lib.drafts.current
  const [note,change]=useState(drafts.get(doc.id)??doc.note)
  const [saving,setSaving]=useState(false)
  async function save(){
    setSaving(true)
    try{
      await lib.edit(doc,{note})
      if(drafts.get(doc.id)===note)drafts.delete(doc.id)
      lib.notify('笔记已保存')
    }catch(e){lib.fail((e as Error).message)}
    finally{setSaving(false)}
  }
  return <div className="stack"><label>文献笔记<textarea disabled={saving} value={note} onChange={e=>{
    const value=e.target.value
    if(value===doc.note)drafts.delete(doc.id)
    else drafts.set(doc.id,value)
    change(value)
  }} rows={5} maxLength={24000} placeholder="记录观点、疑问和下一步想法…"/></label>
    {note!==doc.note && <small>本次打开期间暂存草稿，退出前请保存。</small>}
    <button className="outline" disabled={saving||note===doc.note} onClick={save}>{saving?'正在保存…':note===doc.note?'已保存':'保存笔记'}</button>
  </div>
}

export function Library({lib,read,search,compare,ask}:{lib:LibraryState,read:GoRead,search:(q:string)=>void,compare:()=>void,ask:()=>void}) {
  const [tab,setTab]=useState('全部文献')
  const [q,query]=useState('')
  const [sort,order]=useState('按添加时间')
  useEffect(()=>{if(lib.importing){setTab('全部文献');query('')}},[lib.importing])
  const file=useRef<HTMLInputElement>(null)
  const data=lib.docs.filter(d=>[d.title,d.author,d.year,d.tags,d.doi].join(' ').toLowerCase().includes(q.toLowerCase()) &&
    (tab==='全部文献' || (tab==='最近阅读'?!!d.last:tab==='已收藏'?d.starred:!d.last)))
  if(tab==='最近阅读') data.sort((a,b)=>b.last-a.last)
  else if(sort==='按发表年份') data.sort((a,b)=>b.year.localeCompare(a.year))
  else if(sort==='按题名') data.sort((a,b)=>a.title.localeCompare(b.title))
  const d=data.find(w=>w.id===lib.active)||data[0]
  return <>
    <div className="row wrap"><h2>{lib.project || '我的文献库'}　<small>共 {lib.docs.length} 篇</small></h2>
      <button className="primary" disabled={!!lib.importing} onClick={()=>file.current?.click()}><Plus size={18}/>{lib.importing?'正在导入…':'导入 PDF'}</button>
      <input ref={file} hidden multiple type="file" accept=".pdf" onChange={e=>{
        void lib.upload(Array.from(e.target.files||[]));e.target.value=''
      }}/>
    </div>
    <div className="tabs wrap">{['全部文献','最近阅读','已收藏','未读'].map(t=><button key={t} className={tab===t?'chosen':''} onClick={()=>setTab(t)}>{t}</button>)}
      <label className="find"><Search size={16}/><input placeholder="搜索文献库" value={q} onChange={e=>query(e.target.value)}/></label>
    </div>
    <div className="shelf">
      <section>
        <div className="row"><select value={sort} aria-label="文献排序" onChange={e=>order(e.target.value)}><option>按添加时间</option><option>按发表年份</option><option>按题名</option></select>
          <button onClick={()=>lib.select(lib.selected.length?[]:data.slice(0,12).map(w=>w.id))}>{lib.selected.length?'清空选择':'选择前 '+Math.min(12,data.length)+' 篇'}</button></div>
        {!data.length && <p className="empty">这里还没有符合条件的文献。可拖入 PDF 或从文献检索加入。</p>}
        {data.map(w=><div key={w.id} className={'shelfrow '+(d===w?'current':'')}>
          <input type="checkbox" aria-label={'选择 '+w.title} checked={lib.selected.includes(w.id)} onChange={()=>lib.toggle(w.id)}/>
          <FileText size={21} color={w.count?'#008775':'#758693'}/>
          <button className="shelftitle" onClick={()=>lib.focus(w.id)}><b>{w.title}</b><small>{[w.author,w.year,w.count?'PDF · '+w.count+' 页':'仅题录'].filter(Boolean).join('　·　')}</small></button>
          <button aria-label={w.starred?'取消收藏':'收藏'} onClick={()=>lib.edit(w,{starred:!w.starred}).catch(e=>lib.fail(e.message))}><Bookmark size={19} fill={w.starred?'currentColor':'none'}/></button>
        </div>)}
        {lib.selected.length>0 && <div className="batchbar"><b>已选 {lib.selected.length} 篇</b>
          <FolderPlus size={16}/><select aria-label="移入项目" value="-" onChange={async e=>{
            const project=e.target.value
            try {for (const w of lib.shelf.docs.filter(w=>lib.selected.includes(w.id))) await lib.edit(w,{project});lib.select([]);lib.notify('已更新项目')}catch(e){lib.fail((e as Error).message)}
          }}><option disabled value="-">移入项目</option><option value="">未分组</option>{lib.shelf.projects.map(p=><option key={p}>{p}</option>)}</select>
          <button onClick={ask}>提问</button><button className="primary" onClick={compare} disabled={lib.selected.length<2}><Table2 size={16}/>对比文献</button>
        </div>}
      </section>
      {d && <Inspector key={d.id} d={d} lib={lib} read={read} search={search}/>}
    </div>
  </>
}
