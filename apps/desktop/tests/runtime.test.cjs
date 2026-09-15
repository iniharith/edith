const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {Runtime,isLocal,isRoot,environment,health}=require('../src/runtime.cjs');
test('only the exact loopback endpoint is trusted',()=>{
 for(const value of ['http://127.0.0.1:8765/','http://127.0.0.1:8765/v1/chat'])assert.equal(isLocal(value),true);
 for(const value of ['https://127.0.0.1:8765/','http://localhost:8765/','http://127.0.0.1:8766/','http://127.0.0.1:8765.evil.test/','file:///test','garbage'])assert.equal(isLocal(value),false);
});
test('installation must contain Python, service and active model',()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'edith-install-test-'));
 try{assert.equal(isRoot(dir),false);for(const file of ['.venv/Scripts/python.exe','src/edith/server.py','models/base/gemma-4-E2B-it/config.json','models/adapters/edith-v0.13/adapter_config.json']){const target=path.join(dir,file);fs.mkdirSync(path.dirname(target),{recursive:true});fs.writeFileSync(target,'test')};assert.equal(isRoot(dir),true)}finally{assert.equal(path.dirname(dir),fs.realpathSync(os.tmpdir()));fs.rmSync(dir,{recursive:true,force:true})}
});
test('desktop environment pins EDITH and local v0.13 paths',()=>{
 const env=environment('C:/EDITH project');assert.equal(env.EDITH_MODEL,'edith');assert.equal(env.EDITH_MODEL_BACKEND,'gemma4_local');assert.equal(env.EDITH_HOST,'127.0.0.1');assert.equal(env.HF_HUB_OFFLINE,'1');assert.ok(env.EDITH_GEMMA_ADAPTER_PATH.endsWith('edith-v0.13'));assert.ok(env.EDITH_WORKSPACES.startsWith('C:/EDITH project'));
});
test('desktop workspace list includes the real Downloads folder when present',()=>{
 const downloads=path.join(os.homedir(),'Downloads');
 const env=environment('C:/EDITH project');
 assert.ok(env.EDITH_WORKSPACES.split(path.delimiter).includes('C:/EDITH project'));
 if(fs.existsSync(downloads))assert.ok(env.EDITH_WORKSPACES.split(path.delimiter).includes(downloads));
});
test('an adopted server is not killed on app close',async()=>{
 const runtime=new Runtime('unused');await runtime.stop();assert.equal(runtime.child,null);
});
test('health rejects unrelated and incompatible local services',async()=>{
 const original=global.fetch;
 try{global.fetch=async()=>({ok:true,json:async()=>({status:'ok'})});assert.equal(await health(),false);global.fetch=async()=>({ok:true,json:async()=>({status:'ok',model:'edith',backend:'gemma4_local',local_only:true})});assert.equal(await health(),true)}finally{global.fetch=original}
});

test('owned backend process stops without touching the shared service',async()=>{
 const {spawn}=require('node:child_process');
 const child=spawn(process.execPath,['-e','setInterval(()=>{},1000)'],{windowsHide:true,stdio:'ignore'});
 const exited=new Promise(resolve=>child.on('exit',resolve));
 const runtime=new Runtime('unused');runtime.child=child;
 await runtime.stop();await exited;assert.equal(runtime.child,null);assert.notEqual(child.exitCode,null);
});
