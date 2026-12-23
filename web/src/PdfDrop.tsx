import { useEffect, useEffectEvent, useState } from 'react'
import { FileUp } from 'lucide-react'

export function PdfDrop({project, importing, onFiles}:{
  project:string, importing:string, onFiles:(files:File[])=>void
}) {
  const [dragging,show]=useState(false)
  const receive=useEffectEvent(onFiles)
  useEffect(()=>{
    let depth=0
    let timer:number | undefined
    const clear=()=>{window.clearTimeout(timer);depth=0;show(false)}
    const accept=(e:DragEvent)=>{
      if(!e.dataTransfer?.types.includes('Files'))return false
      // Modal pickers (e.g. a citing PDF) have their own destination.
      if(document.querySelector('dialog[open]')){
        if(!(e.target instanceof HTMLInputElement && e.target.type==='file'))e.preventDefault()
        clear()
        return false
      }
      e.preventDefault()
      e.dataTransfer.dropEffect=importing?'none':'copy'
      return !importing
    }
    const hover=(e:DragEvent)=>{
      if(!accept(e))return
      if(e.type==='dragenter')depth++
      show(true)
      // WebView2 can cancel an external drag without a final dragleave.
      window.clearTimeout(timer)
      timer=window.setTimeout(clear,1500)
    }
    const leave=()=>{if(--depth<=0)clear()}
    const drop=(e:DragEvent)=>{
      clear()
      if(accept(e))receive(Array.from(e.dataTransfer!.files))
    }
    window.addEventListener('dragenter',hover,true)
    window.addEventListener('dragover',hover,true)
    window.addEventListener('dragleave',leave,true)
    window.addEventListener('drop',drop,true)
    window.addEventListener('dragend',clear)
    window.addEventListener('blur',clear)
    return ()=>{
      window.clearTimeout(timer)
      window.removeEventListener('dragenter',hover,true)
      window.removeEventListener('dragover',hover,true)
      window.removeEventListener('dragleave',leave,true)
      window.removeEventListener('drop',drop,true)
      window.removeEventListener('dragend',clear)
      window.removeEventListener('blur',clear)
    }
  },[importing])
  if(!dragging)return null
  return <div className="pdf-drop" role="status">
    <div><FileUp size={38}/><h2>松开即可导入 PDF</h2>
      <p>添加到{project?'项目「'+project+'」':'「我的文献」'}</p>
      <small>支持多选 · 每份不超过 32 MB · 自动跳过重复文件</small>
    </div>
  </div>
}
