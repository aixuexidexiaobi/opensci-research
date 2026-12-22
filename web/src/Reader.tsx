import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, ChevronLeft, ChevronRight, Highlighter, Minus, Plus, Search } from 'lucide-react'
import { getDocument, GlobalWorkerOptions, TextLayer, type PDFDocumentProxy } from 'pdfjs-dist'
import worker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { post } from './api'
import { Notes, type Doc, type LibraryState, type GoRead } from './Library'
import { Ask } from './Assistant'
GlobalWorkerOptions.workerSrc=worker

function Thumb({pdf,n}:{pdf:PDFDocumentProxy,n:number}) {
  const ref=useRef<HTMLCanvasElement>(null)
  useEffect(()=>{
    const c=ref.current!
    let stopped=false
    void pdf.getPage(n).then(p=>{
      if(stopped)return
      const viewport=p.getViewport({scale:105/p.getViewport({scale:1}).width})
      c.width=viewport.width;c.height=viewport.height
      return p.render({canvas:c,viewport}).promise
    }).catch(()=>{})
    return ()=>{stopped=true}
  },[pdf,n])
  return <canvas ref={ref}/>
}

export default function Reader({doc,lib,back,read,start,backLabel}:{backLabel:string,doc:Doc,lib:LibraryState,back:()=>void,read:GoRead,start:number}) {
  const [pdf,setPDF]=useState<PDFDocumentProxy>()
  const [toc,setToc]=useState<{title:string,page:number}[]>([])
  const [pages,setPages]=useState<string[]>([])
  const [page,go]=useState(start||doc.page)
  const [languages,setLanguages]=useState<string[]>([])
  const [language,chooseLanguage]=useState('')
  const [scanning,progress]=useState('')
  const [notice,status]=useState('')
  const stopScan=useRef(false)
  const emptyPages=pages.flatMap((p,i)=>p.trim()?[]:[i+1])
  const native=!!pages[page-1]?.trim() && !doc.ocr?.[page]
  useEffect(()=>{
    stopScan.current=false
    void post<string[]>('library/ocr/languages').then(list=>{
      setLanguages(list)
      chooseLanguage(list.find(v=>v==='en-US')||list[0]||'')
    }).catch(e=>status(e.message))
    return ()=>{stopScan.current=true}
  },[doc.id])
  async function scan(numbers:number[]){
    stopScan.current=false
    status('')
    let recognized=0
    try {
      for(const n of numbers) {
        if(stopScan.current)break
        progress('正在识别第 '+n+' 页')
        const res=await post<{text:string}>('library/ocr',{id:doc.id,page:n,language})
        if(!res.text)continue
        recognized++
        setPages(old=>old.map((p,i)=>i+1===n?res.text:p))
      }
      status((stopScan.current?'已停止。':'')+(recognized?'已识别并保存 '+recognized+' 页。':'未识别到文字，请检查语言和图像清晰度。'))
    } catch(e){status((e as Error).message)}
    finally {
      progress('')
      if(recognized)void lib.reload().catch(e=>lib.fail(e.message))
    }
  }
  const names=new Intl.DisplayNames(['zh-CN'],{type:'language'})
  const [zoom,scale]=useState(100)
  const [side,tab]=useState('AI 助手')
  const [outline,navigation]=useState('目录')
  const [find,search]=useState('')
  const [selection,select]=useState<{text:string,rects:number[][]}>()
  const [width,resize]=useState(570)
  const area=useRef<HTMLDivElement>(null)
  const holder=useRef<HTMLDivElement>(null)
  const jump=(n:number)=>{select(undefined);status('');go(n)}
  const matches=pages.flatMap((p,i)=>find.trim() && p.toLowerCase().includes(find.trim().toLowerCase())?[i+1]:[])
  useEffect(()=>{
    let stop=false
    let task:ReturnType<typeof getDocument>|undefined
    const observer=new ResizeObserver(entries=>resize(Math.max(280,entries[0].contentRect.width-32)))
    observer.observe(area.current!)
    async function load(){
      const r=await fetch('/api/library/file',{method:'POST',headers:{'Content-Type':'application/json','X-OpenSci':'web'},body:JSON.stringify({id:doc.id})})
      if(!r.ok)throw Error('读取文献失败。')
      const data=await r.arrayBuffer()
      if(stop)return
      task=getDocument({data,cMapUrl:'/pdf/cmaps/',cMapPacked:true,standardFontDataUrl:'/pdf/standard_fonts/',wasmUrl:'/pdf/wasm/',iccUrl:'/pdf/iccs/'})
      const file=await task.promise
      if(stop)return
      setPDF(file)
      const entries=await file.getOutline()
      const list:{title:string,page:number}[]=[]
      async function walk(items:NonNullable<typeof entries>) {
        for(const e of items) {
          const d=typeof e.dest==='string'?await file.getDestination(e.dest):e.dest
          if(d?.[0]!=null)list.push({title:e.title,page:(typeof d[0]==='number'?d[0]:await file.getPageIndex(d[0]))+1})
          if(e.items.length)await walk(e.items)
        }
      }
      if(entries)await walk(entries)
      if(!stop)setToc(list)
    }
    void load().catch(()=>{if(!stop)lib.fail('未能完整读取 PDF，请检查文件和密码保护。')})
    void post<string[]>('library/content',{id:doc.id}).then(setPages).catch(e=>lib.fail(e.message))
    return ()=>{stop=true;observer.disconnect();void task?.destroy()}
  },[doc.id])
  useEffect(()=>{
    if (!pdf)return
    let stopped=false
    let text:TextLayer|undefined
    let cancel:(()=>void)|undefined
    const host=holder.current!
    const canvas=document.createElement('canvas')
    const layer=document.createElement('div')
    layer.className='pdfText'
    host.replaceChildren(canvas,layer)
    async function render(){
      const p=await pdf!.getPage(page)
      if(stopped)return
      const viewport=p.getViewport({scale:width*zoom/100/p.getViewport({scale:1}).width})
      const ratio=Math.min(2,window.devicePixelRatio)
      host.style.width=viewport.width+'px';host.style.height=viewport.height+'px'
      host.style.setProperty('--total-scale-factor',String(viewport.scale*viewport.userUnit))
      canvas.width=viewport.width*ratio;canvas.height=viewport.height*ratio
      const job=p.render({canvas,viewport,transform:[ratio,0,0,ratio,0,0]})
      cancel=()=>job.cancel()
      text=new TextLayer({textContentSource:p.streamTextContent(),container:layer,viewport})
      await Promise.all([text.render(),job.promise])
    }
    void render().catch(()=>{if(!stopped)lib.fail('当前页渲染失败，请尝试切换页码。')})
    return ()=>{stopped=true;cancel?.();text?.cancel()}
  },[pdf,page,width,zoom])
  useEffect(()=>{area.current?.scrollTo(0,0);void lib.edit(doc,{page}).catch(e=>lib.fail(e.message))},[page])
  function capture(){
    const selection=window.getSelection()
    const root=holder.current!
    if(!selection?.rangeCount || !selection.toString().trim() || !root.contains(selection.anchorNode) || !root.contains(selection.focusNode))return
    const b=root.getBoundingClientRect()
    const rects=Array.from(selection.getRangeAt(0).getClientRects()).filter(r=>r.width>0 && r.height>0).slice(0,80)
      .map(r=>[(r.x-b.x)/b.width,(r.y-b.y)/b.height,r.width/b.width,r.height/b.height])
    if(rects.length)select({text:selection.toString().trim().slice(0,2000),rects})
  }
  const marks=doc.marks.filter(m=>m.page===page)
  return <div className="reader">
    <div className="row"><button onClick={back}><ArrowLeft size={17}/>{backLabel}</button><b>{doc.title}</b></div>
    <div className="reader-grid">
      <div className="outline-pane">
        <div className="tabs">{['目录','缩略图'].map(n=><button className={outline===n?'chosen':''} key={n} onClick={()=>navigation(n)}>{n}</button>)}</div>
        <label className="find"><Search size={15}/><input placeholder="搜索全文" value={find} onChange={e=>search(e.target.value)}/></label>
        {find.trim()?<><small>找到 {matches.length} 页</small>{matches.map(n=><button key={n} onClick={()=>jump(n)}>第 {n} 页</button>)}</>:
        outline==='目录' && toc.length?toc.map((e,i)=><button key={i} className={e.page===page?'on':''} onClick={()=>jump(e.page)}>{e.title}</button>):
        Array.from({length:doc.count},(_,i)=>i+1).map(n=><button className={page===n?'on':''} key={n} onClick={()=>jump(n)}>
          {pdf && outline==='缩略图' && Math.abs(n-page)<6 && <Thumb pdf={pdf} n={n}/>}第 {n} 页</button>)}
      </div>
      <div className="readmain">
        <div className="readtools">
          <button disabled={page===1} aria-label="上一页" onClick={()=>jump(page-1)}><ChevronLeft/></button>
          <select aria-label="当前页" value={page} onChange={e=>jump(+e.target.value)}>{pages.map((_,i)=><option key={i} value={i+1}>{i+1} / {doc.count}</option>)}</select>
          <button disabled={page===doc.count} aria-label="下一页" onClick={()=>jump(page+1)}><ChevronRight/></button>
          <button aria-label="缩小" disabled={zoom<=60} onClick={()=>scale(zoom-10)}><Minus size={17}/></button>
          <span>{zoom}%</span>
          <button aria-label="放大" disabled={zoom>=240} onClick={()=>scale(zoom+10)}><Plus size={17}/></button>
          <button disabled={!selection} onClick={async()=>{if(selection){
            await lib.edit(doc,{marks:[...doc.marks,{page,...selection}]}).then(()=>{select(undefined);tab('高亮')}).catch(e=>lib.fail(e.message))
          }}}><Highlighter size={17}/>高亮</button>
        </div>
        <div className="paper-scroll" ref={area}>
          <div className="paper"><div ref={holder} onMouseUp={capture}/>
            {marks.flatMap((m,k)=>m.rects.map(([l,t,w,h],i)=><i key={k+'-'+i} style={{left:l*100+'%',top:t*100+'%',width:w*100+'%',height:h*100+'%'}}/>))}
          </div>
        </div>
      </div>
      <div className="readside"><div className="tabs">{['AI 助手','笔记','高亮','文字'].map(t=><button key={t} className={side===t?'chosen':''} onClick={()=>tab(t)}>{t}</button>)}</div>
        {side==='文字'?<div className="stack ocr">
          <b>第 {page} 页 · {doc.ocr?.[page]?'OCR 识别文字':native?'原生文本':'未检测到文本层'}</b>
          <small>Windows 本机 OCR 仅处理扫描页。识别结果可用于查找、问答和对比，请对照 PDF 核实。</small>
          {languages.length?<><label>识别语言<select disabled={!!scanning} value={language} onChange={e=>chooseLanguage(e.target.value)}>
            {languages.map(lang=><option key={lang} value={lang}>{names.of(lang)||lang}</option>)}</select></label>
            {scanning?<button className="outline" onClick={()=>{stopScan.current=true}}>{scanning} · 停止</button>:
              <><button className="primary" disabled={native||!pages.length} onClick={()=>scan([page])}>{doc.ocr?.[page]?'重新识别本页':'识别本页'}</button>
                {!!emptyPages.length && <button className="outline" onClick={()=>scan(emptyPages)}>识别全部无文本页 · {emptyPages.length} 页</button>}</>}
          </>:<small>未找到本机识别语言。请在 Windows 语言设置中安装相应 OCR 组件。</small>}
          {notice && <small role="status">{notice}</small>}
          {pages[page-1]?.trim() && <div className="ocrtext">{pages[page-1]}</div>}
        </div>:side==='笔记'?<Notes doc={doc} lib={lib}/>:side==='高亮'?<>
          {!doc.marks.length && <small>用鼠标选择 PDF 文字，然后点击上方的“高亮”。</small>}
          {doc.marks.map((m,i)=><blockquote key={i}>{m.text}<div className="row"><button onClick={()=>jump(m.page)}>第 {m.page} 页</button>
            <button onClick={()=>lib.edit(doc,{marks:doc.marks.filter((_,k)=>k!==i)}).catch(e=>lib.fail(e.message))}>取消高亮</button></div></blockquote>)}
        </>:<>{pages.length>0 && !pages[page-1]?.trim()?<button className="outline scanpage" onClick={()=>tab('文字')}>扫描页 · 打开文字识别</button>:
            <small>{doc.ocr?.[page]?'本页使用 OCR 识别结果，请对照原图。':'选择正文后可针对选区提问，或在页面下方切换到全文。'}</small>}
          <Ask key={page} lib={lib} doc={doc} page={page} selection={selection?.text} read={(id,p)=>id===doc.id?jump(p!):read(id,p)}/></>}
      </div>
    </div>
  </div>
}
