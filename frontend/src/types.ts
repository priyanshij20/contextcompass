export type ContextKind = 'goal'|'constraint'|'preference'|'assumption'|'decision'
export type ContextStatus = 'active'|'questionable'|'superseded'
export type Message = { id:string; turn:number; role:'user'|'assistant'; text:string }
export type ContextItem = { id:string; kind:ContextKind; statement:string; source_turn:number; origin:'user'|'ai'; status:ContextStatus; confidence:number }
export type Dependency = { id:string; context_id:string; message_id:string; label:string; strength:'strong'|'possible'; rationale:string; repaired:boolean }
export type DriftEvent = { id:string; context_id:string; old_statement:string; proposed_statement:string; trigger_turn:number; trigger_text:string; status:'pending'|'accepted'|'dismissed' }
export type AppState = { messages:Message[]; context:ContextItem[]; dependencies:Dependency[]; drift_events:DriftEvent[] }
export type StudyCondition = 'chat'|'ledger'|'full'
export type SessionOptions = { condition?:StudyCondition; participant_id?:string; scenario_id?:string }
export type SessionInfo = {
  id:string; participant_id:string|null; version:number; created_at:string; updated_at:string
  metadata:{ condition:StudyCondition; scenario_id?:string|null; provider:string; model:string|null; prompt_version:string }
}
