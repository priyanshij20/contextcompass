import assert from 'node:assert/strict'
import test from 'node:test'
import { capabilities, conditions } from '../src/study.ts'

test('conditions expose exactly their assigned interaction capabilities',()=>{
  assert.deepEqual(conditions.map(condition=>condition.id),['chat','ledger','full'])
  assert.deepEqual(capabilities('chat'),{ledger:false,review:false})
  assert.deepEqual(capabilities('ledger'),{ledger:true,review:false})
  assert.deepEqual(capabilities('full'),{ledger:true,review:true})
})
