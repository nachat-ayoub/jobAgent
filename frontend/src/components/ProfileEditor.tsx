import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { useEffect, useRef, useState } from "react"
import { profileRequest, type Fact, type ProfileItem, type Section } from "@/lib/profile"
export type Editing = {mode:"add"|"edit"|"review"; initial:Fact; id?:number; matches?:number[]; revision:number}

export function ProfileEditor({editor,sections,entries,onClose,onSave,busy,error}:{
  editor:Editing; sections:Section[]; entries:ProfileItem[]; onClose:()=>void
  onSave:(fact:Fact, target?:number)=>void; busy:boolean; error:string
}) {
  const [fact,setFact] = useState(editor.initial)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {dialog.current?.showModal()},[])
  const languageEdit = editor.mode === "edit" && ["language", "programming"].includes(editor.initial.section)
  const spec = sections.find(s => s.key === fact.section)
  const matches = entries.filter(i => i.section === fact.section && (
    !spec?.multiple || (editor.mode === "review" && (editor.matches?.includes(i.id) || i.value.trim().toLowerCase() === fact.value.trim().toLowerCase()))
  ))
  const [choice,setChoice] = useState<number>()
  const previous = matches.length===1 ? matches[0] : matches.find(i=>i.id===choice)
  const [suggesting,setSuggesting] = useState(false)
  const [hint,setHint] = useState("")
  async function suggest() {
    setSuggesting(true)
    try {
      const response = await profileRequest("/proposals/"+editor.id+"/suggest-section",{method:"POST",body:""})
      const {section} = await response.json()
      if (sections.some(s=>s.key===section)) {
        setFact(current=>({...current,section,fields:{}}))
        setHint("Suggested field selected. Check the field and excerpt before saving.")
      } else setHint("No local suggestion available. Choose the field manually.")
    } catch {setHint("Local suggestion unavailable. Choose the field manually.")}
    finally {setSuggesting(false)}
  }
  const replacing = previous && editor.mode !== "edit"
  return <dialog ref={dialog} onCancel={e=>{e.preventDefault(); if (!busy) onClose()}} aria-labelledby="editor-title" className="profile-dialog">
    <form onSubmit={e=>{e.preventDefault(); onSave({...fact,value:fact.value.trim(),
      fields:Object.fromEntries(Object.entries(fact.fields).filter(([,v])=>v.trim()))},
      editor.mode === "edit" ? editor.id : previous?.id)}}>
      <h2 id="editor-title">{editor.mode === "review" ? "Review imported information" : editor.mode === "edit" ? "Edit verified entry" : "Add verified entry"}</h2>
      {editor.initial.section==="unassigned" && editor.mode==="review" && <Button type="button" disabled={busy || suggesting} onClick={()=>void suggest()}>{suggesting?"Checking field label…":"Suggest field from label"}</Button>}
      {hint && <p role="status">{hint}</p>}
      <label>Profile field<NativeSelect value={fact.section} disabled={(editor.mode==="edit" && !languageEdit) || suggesting} required onChange={e=>setFact({...fact,section:e.target.value,fields:e.target.value==="programming" && fact.fields.level ? {details:fact.fields.level} : {}})}>
        {!spec && <NativeSelectOption value="unassigned">Choose a field</NativeSelectOption>}
        {sections.filter(s=>!languageEdit || ["language", "programming"].includes(s.key)).map(s=><NativeSelectOption key={s.key} value={s.key}>{s.label}</NativeSelectOption>)}</NativeSelect></label>
      <label>{spec?.label ?? "Extracted text"}<Textarea required maxLength={6000} value={fact.value} onChange={e=>setFact({...fact,value:e.target.value})}/></label>
      {Object.entries(spec?.fields ?? {}).map(([key,label])=><label key={key}>{label}<Textarea maxLength={6000} required={key==="answer"} value={fact.fields[key] ?? ""} onChange={e=>setFact({...fact,fields:{...fact.fields,[key]:e.target.value}})}/></label>)}
      {editor.mode==="review" && matches.length>1 && <label>Verified entry to replace<NativeSelect required value={choice ?? ""} onChange={e=>setChoice(Number(e.target.value))}><NativeSelectOption value="">Select an entry</NativeSelectOption>{matches.map(i=><NativeSelectOption key={i.id} value={i.id}>{i.value} (#{i.id})</NativeSelectOption>)}</NativeSelect></label>}
      {replacing && <div><p>Saving will replace the current value “{previous.value}”.</p>{Object.entries(previous.fields).map(([key,value])=><p key={key}><strong>{spec?.fields[key]}</strong> · {value}</p>)}</div>}
      {error && <p role="alert">{error}</p>}
      <div className="profile-actions"><Button type="button" disabled={busy} onClick={onClose}>Cancel</Button>
        <Button className="primary" disabled={busy || suggesting || !spec || !fact.value.trim() || (editor.mode==="review" && matches.length>1 && !previous)}>{replacing ? "Confirm replacement" : "Save as verified"}</Button></div>
    </form>
  </dialog>
}
