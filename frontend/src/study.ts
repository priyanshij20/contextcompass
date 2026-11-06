import type { StudyCondition } from './types'

export const conditions: { id: StudyCondition; label: string; description: string }[] = [
  { id: 'chat', label: 'Conventional chat', description: 'Conversation only.' },
  { id: 'ledger', label: 'Ledger baseline', description: 'Conversation with a context ledger and source turns.' },
  { id: 'full', label: 'Full ContextCompass', description: 'Context review, downstream impact, and selective repair.' },
]

export function capabilities(condition: StudyCondition) {
  return { ledger: condition !== 'chat', review: condition === 'full' }
}
