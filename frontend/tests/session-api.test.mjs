import assert from 'node:assert/strict'
import test from 'node:test'

let imports = 0
function browser(t, href='http://localhost:5173/', stored=null) {
  const original = {}
  for (const name of ['fetch','window','localStorage','history']) original[name]=globalThis[name]
  t.after(()=>{for (const [name,value] of Object.entries(original)) {
    if(value===undefined)delete globalThis[name];else globalThis[name]=value
  }})
  const values=new Map(stored ? [['contextcompass.session',stored]] : [])
  globalThis.window={location:{href,get search(){return new URL(this.href).search}}}
  globalThis.localStorage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)}
  globalThis.history={replaceState:(_state,_unused,url)=>{window.location.href=String(url)}}
  return values
}
const response=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}})
const fresh=()=>import(`../src/api.ts?session-test=${imports++}`)

test('concurrent initial loads create one session and consistently send its header', async t=>{
  const values=browser(t)
  let creations=0
  const headers=[]
  globalThis.fetch=async(url,options)=>{
    if(url.endsWith('/sessions')){creations++;return response({id:'session_a'},201)}
    headers.push(options.headers['X-ContextCompass-Session'])
    return response({messages:[],context:[],dependencies:[],drift_events:[]})
  }
  const {api}=await fresh()
  await Promise.all([api.state(),api.state()])
  assert.equal(creations,1)
  assert.deepEqual(headers,['session_a','session_a'])
  assert.equal(values.get('contextcompass.session'),'session_a')
  assert.equal(new URL(window.location.href).searchParams.get('session'),'session_a')
})

test('resume link takes precedence over stored session',async t=>{
  browser(t,'http://localhost:5173/?session=resume_id','older_id')
  globalThis.fetch=async(url,options)=>{
    assert.ok(url.endsWith('/state'))
    assert.equal(options.headers['X-ContextCompass-Session'],'resume_id')
    return response({messages:[]})
  }
  const {api}=await fresh()
  await api.state()
})

test('missing session is reported and new session explicitly recovers',async t=>{
  const values=browser(t,'http://localhost:5173/','missing_id')
  globalThis.fetch=async(url,options)=>{
    if(url.endsWith('/sessions'))return response({id:'new_id'},201)
    if(options.headers['X-ContextCompass-Session']==='missing_id')return response({detail:'Session not found'},404)
    return response({messages:[],context:[],dependencies:[],drift_events:[]})
  }
  const {api}=await fresh()
  await assert.rejects(api.state(),/Session not found/)
  assert.equal(values.get('contextcompass.session'),'missing_id')
  await api.newSession()
  assert.equal(values.get('contextcompass.session'),'new_id')
})

test('opening setup without a saved session does not create one automatically',async t=>{
  browser(t)
  globalThis.fetch=async()=>{throw new Error('Unexpected request before assignment')}
  const {api}=await fresh()
  assert.equal(await api.sessionInfo(),null)
})

test('launch posts assignment and IDs, and resume reads their metadata',async t=>{
  const values=browser(t)
  const session={id:'assigned',participant_id:'P001',metadata:{condition:'ledger',scenario_id:'task-a'}}
  globalThis.fetch=async(url,options)=>{
    if(url.endsWith('/sessions')){
      assert.deepEqual(JSON.parse(options.body),{condition:'ledger',participant_id:'P001',scenario_id:'task-a'})
      return response(session,201)
    }
    if(url.endsWith('/sessions/assigned'))return response(session)
    assert.equal(options.headers['X-ContextCompass-Session'],'assigned')
    return response({messages:[],context:[],dependencies:[],drift_events:[]})
  }
  const {api}=await fresh()
  const launched=await api.launchSession({condition:'ledger',participant_id:'P001',scenario_id:'task-a'})
  assert.deepEqual(launched.session,session)
  assert.equal(values.get('contextcompass.session'),'assigned')
  assert.deepEqual(await api.sessionInfo(),session)
})

test('failed launch leaves the current selection and resume URL intact',async t=>{
  const values=browser(t,'http://localhost:5173/?session=original','original')
  globalThis.fetch=async(url)=>url.endsWith('/sessions') ? response({id:'failed_new'},201) : response({detail:'Unavailable'},503)
  const {api}=await fresh()
  await assert.rejects(api.launchSession({condition:'chat'}),/Unavailable/)
  assert.equal(values.get('contextcompass.session'),'original')
  assert.equal(new URL(window.location.href).searchParams.get('session'),'original')
})
