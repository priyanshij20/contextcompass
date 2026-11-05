import type { AppState, Dependency, Message } from './types'

export type ImpactedOutput = { message: Message; dependencies: Dependency[] }

// Impact concerns answers produced before the change's evidence arrived.
// Later explanations of the review itself are part of the ongoing conversation.
export function groupImpactedOutputs(state: AppState): ImpactedOutput[] {
  const messages = new Map(state.messages.map(message => [message.id, message]))
  const accepted = state.drift_events.filter(event => event.status === 'accepted')
  const grouped = new Map<string, ImpactedOutput>()
  for (const dependency of state.dependencies) {
    const message = messages.get(dependency.message_id)
    if (dependency.repaired || !message || message.role !== 'assistant') continue
    const changed = accepted.some(event =>
      event.context_id === dependency.context_id && message.turn < event.trigger_turn)
    if (!changed) continue
    let output = grouped.get(message.id)
    if (!output) {
      output = { message, dependencies: [] }
      grouped.set(message.id, output)
    }
    output.dependencies.push(dependency)
  }
  return [...grouped.values()].sort((a, b) => a.message.turn - b.message.turn)
}
