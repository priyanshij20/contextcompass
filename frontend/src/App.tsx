import { useEffect, useMemo, useState } from 'react'
import { api } from './api'
import { groupImpactedOutputs } from './impact'
import type { AppState, ContextItem } from './types'

const empty:AppState={messages:[],context:[],dependencies:[],drift_events:[]}
const demoPrompts=[
  'I am planning a 4-day NYC trip and my total budget is $1000 including the hotel.',
  'What kind of hotel should I choose?',
  'How long should I stay?',
  'My employer will reimburse the hotel separately.'
]

function ContextCard({item}:{item:ContextItem}){
  return <div className={`context-card ${item.status}`}>
    <div className="context-meta"><span className="kind">{item.kind}</span><span>Turn {item.source_turn} · {item.origin}</span></div>
    <div>{item.statement}</div>
    {item.status!=='active' && <div className="status">{item.status}</div>}
  </div>
}

export default function App(){
  const [state,setState]=useState<AppState>(empty)
  const [input,setInput]=useState('')
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState('')
  const pending=state.drift_events.find(e=>e.status==='pending')
  const impacted=useMemo(()=>groupImpactedOutputs(state),[state])

  useEffect(()=>{api.state().then(setState).catch(e=>setError(e instanceof Error ? e.message : 'Unable to load conversation')).finally(()=>setLoading(false))},[])
  async function send(text=input){ if(!text.trim()||loading)return; setLoading(true); setError(''); try{setState(await api.message(text)); setInput('')} catch(e){setError(e instanceof Error ? e.message : 'Unable to send message')} finally{setLoading(false)} }
  async function action(fn:()=>Promise<AppState>){if(loading)return;setLoading(true);setError('');try{setState(await fn())}catch(e){setError(e instanceof Error ? e.message : 'Unable to complete action')}finally{setLoading(false)}}
  async function exportSession(){if(loading)return;setLoading(true);setError('');try{await api.exportSession()}catch(e){setError(e instanceof Error ? e.message : 'Unable to export session')}finally{setLoading(false)}}

  return <div className="app-shell">
    <header><div><h1>ContextCompass</h1><p>Detecting and repairing assumption drift in long-form AI conversations</p></div><div className="session-actions"><button className="ghost" disabled={loading} onClick={()=>action(api.newSession)}>New session</button><button className="ghost" disabled={loading} onClick={exportSession}>Export session</button><button className="ghost" disabled={loading} onClick={()=>action(api.reset)}>Reset demo</button></div></header>
    <main>
      <section className="chat-panel">
        <div className="panel-title"><span>Conversation</span><span className="badge">Prototype condition: Full ContextCompass</span></div>
        <div className="messages">
          {state.messages.length===0 && <div className="empty-state"><h2>Try the seeded study scenario</h2><p>Use the chips below in order. The fourth message implicitly changes an earlier budget constraint.</p><div className="prompt-grid">{demoPrompts.map((p,i)=><button key={p} disabled={loading} onClick={()=>send(p)}><b>{i+1}</b>{p}</button>)}</div></div>}
          {state.messages.map(m=><div key={m.id} id={m.id} className={`message ${m.role}`}><div className="turn">Turn {m.turn}</div><div>{m.text}</div></div>)}
        </div>
        {error && <div className="request-error" role="alert">{error}</div>}
        <div className="composer"><input value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')send()}} placeholder="Continue the conversation…"/><button onClick={()=>send()} disabled={loading}>{loading ? 'Working…' : 'Send'}</button></div>
      </section>

      <aside className="context-panel">
        <div className="panel-title"><span>Context ledger</span><span className="badge">{state.context.filter(c=>c.status==='active').length} active</span></div>
        <div className="ledger-help">Visible conversational state with provenance. Questionable items require user review rather than silent repair.</div>
        {state.context.length===0 ? <div className="muted">Context will appear here as the conversation develops.</div> :
          ['goal','constraint','preference','assumption','decision'].map(kind=>{
            const items=state.context.filter(c=>c.kind===kind)
            return items.length ? <div key={kind} className="context-group"><h3>{kind}s</h3>{items.map(item=><ContextCard key={item.id} item={item}/>)}</div>:null
          })}

        {impacted.length>0 && <div className="impact-section"><h2>Downstream impact</h2><p>These earlier outputs depended on the changed context.</p>{impacted.map(output=><div className="impact-card" key={output.message.id}>
          <div className="impact-head"><b>Answer from turn {output.message.turn}</b><span>{output.dependencies.length} affected context {output.dependencies.length===1 ? 'item' : 'items'}</span></div>
          <a className="impact-source" href={`#${output.message.id}`}>View original answer</a>
          {output.dependencies.map(d=><div className="impact-reason" key={d.id}><b>{d.label} · {d.strength}</b><p>{d.rationale}</p></div>)}
          <button disabled={loading} onClick={()=>action(()=>api.repair(output.dependencies[0].id))}>Regenerate affected output</button>
        </div>)}</div>}
      </aside>
    </main>

    {pending && <div className="overlay"><div className="drift-modal"><div className="warning">Context change detected</div><h2>An earlier constraint may be stale</h2><div className="compare"><div><span>OLD · Turn source</span><p>{pending.old_statement}</p></div><div className="arrow">→</div><div><span>PROPOSED UPDATE · Turn {pending.trigger_turn}</span><p>{pending.proposed_statement}</p></div></div><div className="trigger">Trigger: “{pending.trigger_text}”</div><p className="explain">Accepting the update will not silently rewrite prior answers. ContextCompass will first reveal which previous recommendations depended on the old assumption.</p>{error && <div className="request-error" role="alert">{error}</div>}<div className="modal-actions"><button className="ghost" disabled={loading} onClick={()=>action(()=>api.dismissDrift(pending.id))}>Keep old constraint</button><button disabled={loading} onClick={()=>action(()=>api.acceptDrift(pending.id))}>Accept update & inspect impact</button></div></div></div>}
  </div>
}
