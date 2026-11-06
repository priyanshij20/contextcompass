import type { AppState, SessionInfo, SessionOptions } from './types'
const API='http://localhost:8000/api'
const SESSION_KEY='contextcompass.session'
let sessionPromise:Promise<string>|null=null
async function raw(path:string, options?:RequestInit, sessionId?:string){
  const res=await fetch(`${API}${path}`,{...options,headers:{'Content-Type':'application/json',...(sessionId ? {'X-ContextCompass-Session':sessionId} : {}),...options?.headers}})
  if(!res.ok){
    const error=await res.json().catch(()=>null)
    throw new Error(typeof error?.detail==='string' ? error.detail : `Request failed (${res.status})`)
  }
  return res.json()
}
function saveSession(id:string){
  localStorage.setItem(SESSION_KEY,id)
  const url=new URL(window.location.href)
  url.searchParams.set('session',id)
  history.replaceState(null,'',url)
  sessionPromise=Promise.resolve(id)
}
async function ensureSession():Promise<string>{
  if(!sessionPromise)sessionPromise=(async()=>{
    const existing=new URLSearchParams(window.location.search).get('session') ?? localStorage.getItem(SESSION_KEY)
    if(existing){saveSession(existing);return existing}
    const session=await raw('/sessions',{method:'POST',body:JSON.stringify({})})
    saveSession(session.id)
    return session.id
  })().catch(error=>{sessionPromise=null;throw error})
  return sessionPromise
}
async function request(path:string, options?:RequestInit):Promise<AppState>{
  const data=await raw(path,options,await ensureSession())
  return data.state ?? data
}
async function launchSession(options:SessionOptions={}):Promise<{session:SessionInfo;state:AppState}>{
  const session:SessionInfo=await raw('/sessions',{method:'POST',body:JSON.stringify(options)})
  // Commit the browser's selection only once the new session can be loaded.
  const state:AppState=await raw('/state',undefined,session.id)
  saveSession(session.id)
  return {session,state}
}
export const api={
  sessionInfo:async():Promise<SessionInfo|null>=>{
    const id=new URLSearchParams(window.location.search).get('session') ?? localStorage.getItem(SESSION_KEY)
    return id ? raw(`/sessions/${encodeURIComponent(id)}`) : null
  },
  launchSession,
  newSession:async(options:SessionOptions={})=>(await launchSession(options)).state,
  exportSession:async()=>{
    const id=await ensureSession()
    const data=await raw(`/sessions/${encodeURIComponent(id)}/export`)
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
    const link=document.createElement('a')
    link.href=url;link.download=`contextcompass-${id}.json`;link.click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  },
  state:()=>request('/state'),
  reset:()=>request('/reset',{method:'POST'}),
  message:(text:string)=>request('/message',{method:'POST',body:JSON.stringify({text})}),
  acceptDrift:(id:string)=>request(`/drift/${id}/accept`,{method:'POST'}),
  dismissDrift:(id:string)=>request(`/drift/${id}/dismiss`,{method:'POST'}),
  repair:(id:string)=>request(`/dependency/${id}/repair`,{method:'POST'})
}
