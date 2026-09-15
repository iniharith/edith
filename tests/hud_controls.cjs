const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
function app(media={}) {
  const nodes=new Map();
  function element(){const classes=new Set(); return {value:'',children:[],hidden:false,open:false,style:{},classList:{add:x=>classes.add(x),remove:x=>classes.delete(x),toggle:(x,v)=>v?classes.add(x):classes.delete(x)},setAttribute(){},removeAttribute(){},append(...x){this.children.push(...x)},prepend(x){this.children.unshift(x)},replaceChildren(...x){this.children=x;if(x[0]?.value)this.value=x[0].value},querySelector(){return null},scrollIntoView(){},focus(){},close(){this.open=false},showModal(){this.open=true},play:async()=>{},getContext:()=>({fillRect(){}})};}
  const get=id=>{if(!nodes.has(id))nodes.set(id,element());return nodes.get(id)};
  const context=vm.createContext({document:{body:element(),hidden:false,getElementById:get,createElement:element,querySelectorAll:()=>[],addEventListener(){}},navigator:{mediaDevices:media},location:{hash:'',pathname:'/'},history:{replaceState(){}},innerWidth:700,innerHeight:800,setInterval(){},setTimeout,clearTimeout,addEventListener(){},URLSearchParams,AbortController,ArrayBuffer,TextDecoder,fetch:async(path)=>path.startsWith('/v1/display/activity')?new Promise(()=>{}):({ok:true,json:async()=>({workspaces:['C:/test']})})});
  context.window=context;
  vm.runInContext(fs.readFileSync('apps/hud/hud.js','utf8'),context);
  return {context,nodes,run:s=>vm.runInContext(s,context)};
}
test('unsupported capture is disabled',()=>{const a=app();assert.equal(a.nodes.get('screen').disabled,true);assert.equal(a.nodes.get('mic').disabled,true)});
test('late screen permission result is stopped after pause',async()=>{
  let resolve,stops=0;
  const a=app({getDisplayMedia:()=>new Promise(r=>resolve=r)});
  a.run('connected=true'); const start=a.run("startVisual('screen')");a.run('stopCamera()');
  resolve({getTracks:()=>[{stop(){stops++}}]}); await start;
  assert.equal(stops,1);assert.equal(a.run('cameraStream'),null);assert.equal(a.nodes.get('visualPreview').hidden,true);
});
test('stopping active capture closes tracks and aborts observation',()=>{
  const a=app();a.context.stops=0;
  a.run('cameraStream={getTracks:()=>[{stop:()=>stops++}]};observeRequest=new AbortController();live=true;stopCamera()');
  assert.equal(a.context.stops,1);assert.equal(a.run('observeRequest.signal.aborted'),true);assert.equal(a.run('live'),false);
});
test('stop and resume leave sensors off',async()=>{
  const a=app();await Promise.resolve();await Promise.resolve();a.run('connected=true');await a.nodes.get('stop').onclick();
  assert.equal(a.run('stopped'),true);assert.equal(a.nodes.get('send').disabled,true);
  await a.nodes.get('resume').onclick();assert.equal(a.run('stopped'),false);assert.equal(a.run('cameraStream'),null);assert.equal(a.run('micStream'),null);
});
test('clarification resumes the pending task instead of starting a new chat',async()=>{
  const a=app(); await new Promise(resolve=>setImmediate(resolve));
  await a.run("handleResult({task_id:'task-x',status:'waiting_input',content:'Which file?',steps:1})");
  const requests=[];
  a.context.fetch=async(path,options)=>{requests.push({path,body:JSON.parse(options.body)});return {ok:true,json:async()=>({status:'completed',content:'Done.',steps:2})}};
  a.run('connected=true');await a.run("ask('settings.py')");
  assert.equal(requests[0].path,'/v1/tasks/task-x/input');assert.equal(requests[0].body.text,'settings.py');assert.equal(a.run('waitingTask'),null);
});

test('shared snapshots render once and older responses cannot restore stale approval',()=>{
  const a=app();
  a.run('sharedEnabled=true;connected=true');
  const snapshot={stream_id:'server-one',conversation_id:'chat-one',revision:2,busy:false,
    messages:[{id:'u1',role:'user',content:'Make the change'},{id:'a1',role:'assistant',content:'Permission required'}],
    result:{task_id:'t1',status:'waiting_approval',content:'Permission required',pending_approval:{tool:'create_file',arguments:{path:'demo.py'}}}};
  a.context.snapshot=snapshot;a.run('renderShared(snapshot)');a.run('renderShared(snapshot)');
  assert.equal(a.nodes.get('transcript').children.length,2);
  assert.equal(a.run('pending.task_id'),'t1');
  a.context.finished={...snapshot,revision:4,result:{task_id:'t1',status:'completed',content:'Done'}};
  a.run('renderShared(finished);renderShared(snapshot)');
  assert.equal(a.run('pending'),null);assert.equal(a.run('sharedRevision'),4);
});

test('remote running state disables sending and reconnect restores readiness',()=>{
  const a=app();a.run('sharedEnabled=true;connected=true');
  a.context.snapshot={stream_id:'server',conversation_id:'chat',revision:1,busy:true,messages:[],result:null};
  a.run('renderShared(snapshot)');assert.equal(a.nodes.get('send').disabled,true);
  a.context.snapshot={...a.context.snapshot,revision:2,busy:false};
  a.run('renderShared(snapshot)');assert.equal(a.nodes.get('send').disabled,false);
  a.run('sharedReady=false;renderShared(snapshot)');assert.equal(a.run('sharedReady'),true);
});
