'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawn, execFile} = require('node:child_process');
const {promisify} = require('node:util');
const execute = promisify(execFile);
const ORIGIN = 'http://127.0.0.1:8765';
function isLocal(url) { try { return new URL(url).origin === ORIGIN; } catch { return false; } }
function isRoot(root) { return !!root && ['.venv/Scripts/python.exe','src/edith/server.py','models/base/gemma-4-E2B-it/config.json','models/adapters/edith-v0.13/adapter_config.json'].every(file=>fs.existsSync(path.join(root,file))); }
function environment(root) {
  const downloads=path.join(os.homedir(),'Downloads');
  const workspaces=fs.existsSync(downloads)?[root,downloads].join(path.delimiter):root;
  return {...process.env, EDITH_WORKSPACES:workspaces, EDITH_DATA_DIR:path.join(root,'data'), EDITH_MODEL:'edith', EDITH_MODEL_BACKEND:'gemma4_local', EDITH_GEMMA_DEVICE:process.env.EDITH_GEMMA_DEVICE || 'hybrid', EDITH_GEMMA_BASE_PATH:path.join(root,'models/base/gemma-4-E2B-it'), EDITH_GEMMA_ADAPTER_PATH:path.join(root,'models/adapters/edith-v0.13'), EDITH_HOST:'127.0.0.1', EDITH_PORT:'8765', HF_HUB_OFFLINE:'1', EDITH_OFFLINE:'true', HF_DEACTIVATE_ASYNC_LOAD:'1', OMP_NUM_THREADS:'2', MKL_NUM_THREADS:'2', PYTHONIOENCODING:'utf-8'};
}
async function health() {
  try {
    const response=await fetch(`${ORIGIN}/health`,{signal:AbortSignal.timeout(1500),redirect:'error'});
    if(!response.ok) return false;
    const result=await response.json();
    return result.status==='ok' && result.model==='edith' && result.backend==='gemma4_local' && result.local_only===true;
  } catch { return false; }
}
class Runtime {
  constructor(root){this.root=root;this.child=null;this.stopping=false;}
  async start(){
    if(this.stopping)throw new Error('EDITH is closing.');
    if(await health()) return this.child?'started':'existing';
    if(this.stopping)throw new Error('EDITH is closing.');
    if (!this.child) {
    const directory=path.join(this.root,'data','desktop');fs.mkdirSync(directory,{recursive:true});
    const output=fs.openSync(path.join(directory,'server.log'),'a');
    const error=fs.openSync(path.join(directory,'server-error.log'),'a');
    this.failure=null;
    try{
      const child=spawn(path.join(this.root,'.venv/Scripts/python.exe'),['-u','-m','edith.server'],{cwd:this.root,env:environment(this.root),windowsHide:true,stdio:['ignore',output,error]});
      this.child=child;
      child.on('error',err=>{this.failure=err;if(this.child===child)this.child=null;});
      child.on('exit',()=>{if(this.child===child)this.child=null;});
    }finally{fs.closeSync(output);fs.closeSync(error);}
    }
    for(let i=0;i<60;i++){
      if(this.stopping)throw new Error('EDITH is closing.');
      if(this.failure)throw this.failure;
      if(!this.child)throw new Error('The local service stopped. See data/desktop/server-error.log.');
      if(await health())return 'started';
      await new Promise(resolve=>setTimeout(resolve,500));
    }
    throw new Error('The local service did not become ready. See data/desktop/server-error.log.');
  }
  async pair(){
    const {stdout}=await execute(path.join(this.root,'.venv/Scripts/python.exe'),['-m','edith.pairing'],{cwd:this.root,env:environment(this.root),windowsHide:true,timeout:15000,maxBuffer:4096});
    const code=stdout.trim();if(!/^[\w-]{32,100}$/.test(code))throw new Error('Could not pair this display.');
    return code;
  }
  async stop(){
    this.stopping=true;
    const child=this.child;
    if(!child || child.exitCode!==null || !child.pid)return;
    // Stop only the process tree launched by this app; an adopted server is left alone.
    try{await execute('taskkill.exe',['/PID',String(child.pid),'/T','/F'],{windowsHide:true,timeout:10000});}catch{}
    this.child=null;
  }
}
module.exports={Runtime,ORIGIN,isLocal,isRoot,environment,health};
