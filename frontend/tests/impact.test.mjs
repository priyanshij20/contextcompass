import assert from 'node:assert/strict'
import test from 'node:test'
import { groupImpactedOutputs } from '../src/impact.ts'

function fixture() {
  return {
    context: [],
    messages: [
      { id: 'hotel', role: 'assistant', turn: 4, text: 'Hotel advice' },
      { id: 'duration', role: 'assistant', turn: 6, text: 'Duration advice' },
      { id: 'review', role: 'assistant', turn: 8, text: 'Review the change' },
    ],
    drift_events: [
      { id: 'change_budget', context_id: 'budget', status: 'accepted', trigger_turn: 7 },
      { id: 'change_share', context_id: 'share', status: 'accepted', trigger_turn: 7 },
    ],
    dependencies: [
      { id: 'hotel_budget', context_id: 'budget', message_id: 'hotel', repaired: false },
      { id: 'hotel_share', context_id: 'share', message_id: 'hotel', repaired: false },
      { id: 'duration_budget', context_id: 'budget', message_id: 'duration', repaired: false },
      { id: 'review_budget', context_id: 'budget', message_id: 'review', repaired: false },
    ],
  }
}

test('one card per original answer with all its affected context together', () => {
  const cards = groupImpactedOutputs(fixture())
  assert.deepEqual(cards.map(card => card.message.id), ['hotel', 'duration'])
  assert.deepEqual(cards[0].dependencies.map(dep => dep.id), ['hotel_budget', 'hotel_share'])
})

test('repairing one answer leaves another affected answer available', () => {
  const state = fixture()
  state.dependencies.filter(dep => dep.message_id === 'hotel').forEach(dep => { dep.repaired = true })
  assert.deepEqual(groupImpactedOutputs(state).map(card => card.message.id), ['duration'])
})

test('pending and dismissed changes do not create impact cards', () => {
  for (const status of ['pending', 'dismissed']) {
    const state = fixture()
    state.drift_events.forEach(event => { event.status = status })
    assert.deepEqual(groupImpactedOutputs(state), [])
  }
})

test('each dependency is compared with its own change trigger', () => {
  const state = fixture()
  state.drift_events[1].trigger_turn = 3
  const cards = groupImpactedOutputs(state)
  assert.deepEqual(cards[0].dependencies.map(dep => dep.id), ['hotel_budget'])
})

test('unknown outputs and user messages are not repair candidates', () => {
  const state = fixture()
  state.messages[0].role = 'user'
  state.dependencies.push({ id: 'missing', message_id: 'unknown', context_id: 'budget', repaired: false })
  assert.deepEqual(groupImpactedOutputs(state).map(card => card.message.id), ['duration'])
})
