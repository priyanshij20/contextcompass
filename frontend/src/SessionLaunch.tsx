import { useState } from 'react'
import { conditions } from './study'
import type { SessionOptions, StudyCondition } from './types'

export default function SessionLaunch({initialCondition,loading,error,onLaunch,onCancel}:{
  initialCondition:StudyCondition; loading:boolean; error:string;
  onLaunch:(options:SessionOptions)=>Promise<void>; onCancel?:()=>void;
}){
  const [condition,setCondition]=useState(initialCondition)
  const [participant,setParticipant]=useState('')
  const [scenario,setScenario]=useState('')
  return <div className="app-shell">
    <header><div><h1>ContextCompass</h1><p>Study session setup</p></div></header>
    <main className="launch-layout"><form className="launch-card" onSubmit={event=>{
      event.preventDefault()
      if(!loading)void onLaunch({condition,participant_id:participant.trim()||undefined,scenario_id:scenario.trim()||undefined})
    }}>
      <h2>Start a study session</h2>
      <p>Choose the assigned condition and study IDs. The condition stays fixed for this session.</p>
      <fieldset disabled={loading}>
        <legend>Study condition</legend>
        {conditions.map(option=><label className={`condition-option ${condition===option.id ? 'selected' : ''}`} key={option.id}>
          <input type="radio" name="condition" value={option.id} checked={condition===option.id} onChange={()=>setCondition(option.id)}/>
          <span><b>{option.label}</b><span>{option.description}</span></span>
        </label>)}
        <div className="study-id-fields">
          <label>Participant ID <span>(optional)</span><input value={participant} onChange={event=>setParticipant(event.target.value)} maxLength={80} placeholder="P001"/></label>
          <label>Scenario ID <span>(optional)</span><input value={scenario} onChange={event=>setScenario(event.target.value)} maxLength={80} placeholder="nyc-budget-01"/></label>
        </div>
      </fieldset>
      {error && <div className="request-error" role="alert">{error}</div>}
      <div className="launch-actions">{onCancel && <button className="ghost" type="button" disabled={loading} onClick={onCancel}>Return to current session</button>}<button disabled={loading} type="submit">{loading ? 'Starting…' : 'Start session'}</button></div>
    </form></main>
  </div>
}
