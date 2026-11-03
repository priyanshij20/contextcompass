import type { AppState } from './types'
const API='http://localhost:8000/api'
async function request(path:string, options?:RequestInit):Promise<AppState>{
  const res=await fetch(`${API}${path}`,{headers:{'Content-Type':'application/json'},...options})
  if(!res.ok){
    const error=await res.json().catch(()=>null)
    throw new Error(typeof error?.detail==='string' ? error.detail : `Request failed (${res.status})`)
  }
  const data=await res.json()
  return data.state ?? data
}
export const api={
  state:()=>request('/state'),
  reset:()=>request('/reset',{method:'POST'}),
  message:(text:string)=>request('/message',{method:'POST',body:JSON.stringify({text})}),
  acceptDrift:(id:string)=>request(`/drift/${id}/accept`,{method:'POST'}),
  dismissDrift:(id:string)=>request(`/drift/${id}/dismiss`,{method:'POST'}),
  repair:(id:string)=>request(`/dependency/${id}/repair`,{method:'POST'})
}
