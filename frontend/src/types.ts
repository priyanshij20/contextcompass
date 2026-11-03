export type ContextKind = 'goal'|'constraint'|'preference'|'assumption'|'decision'
export type ContextStatus = 'active'|'questionable'|'superseded'
export type Message = { id:string; turn:number; role:'user'|'assistant'; text:string }
export type ContextItem = { id:string; kind:ContextKind; statement:string; source_turn:number; origin:'user'|'ai'; status:ContextStatus; confidence:number }
export type Dependency = { id:string; context_id:string; message_id:string; label:string; strength:'strong'|'possible'; rationale:string; repaired:boolean }
export type DriftEvent = { id:string; context_id:string; old_statement:string; proposed_statement:string; trigger_turn:number; trigger_text:string; status:'pending'|'accepted'|'dismissed' }
export type AppState = { messages:Message[]; context:ContextItem[]; dependencies:Dependency[]; drift_events:DriftEvent[] }
