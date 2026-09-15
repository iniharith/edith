'use strict';
const {app,BrowserWindow,Menu,dialog,ipcMain} = require('electron');
const path=require('node:path');
const fs=require('node:fs');
const {Runtime,ORIGIN,isLocal,isRoot,health}=require('./pet-runtime.cjs');
let window=null,runtime=null,quitting=false,starting=false;
const smoke=process.argv.includes('--smoke-test')?{paired:false,workspacesLoaded:false}:null;
let smokeTimer=null;
const rootSettings=()=>path.join(app.getPath('userData'),'installation.json');
const styleSettings=()=>path.join(app.getPath('userData'),'pet-style.json');
app.setName('EDITH Pet');app.setAppUserModelId('local.edith.pet');
app.commandLine.appendSwitch('disable-background-networking');
if(!app.requestSingleInstanceLock()){app.quit();}else{
  app.on('second-instance',()=>{if(window){window.show();window.focus();log('existing pet window focused');}});
  app.whenReady().then(launch).catch(fail);
}
function log(message){const directory=path.join(app.getPath('userData'),'logs');fs.mkdirSync(directory,{recursive:true});fs.appendFileSync(path.join(directory,'pet.log'),`${new Date().toISOString()} ${message}\n`);}
async function fail(error){
  log(`error: ${error.message}`);
  if(smoke){smoke.error=error.message;app.quit();return;}
  const parent=window&&!window.isDestroyed()?window:undefined;
  if(!quitting)await dialog.showMessageBox(parent,{type:'error',title:'EDITH Pet',message:'EDITH Pet could not connect.',detail:error.message,buttons:['Close']});
  if(!parent)app.quit();
}
async function findRoot(){
  let saved='';try{saved=JSON.parse(fs.readFileSync(rootSettings(),'utf8')).root;}catch{}
  const portable=process.env.PORTABLE_EXECUTABLE_DIR;
  const candidates=[portable,portable&&path.resolve(portable,'../../..'),path.dirname(app.getPath('exe')),path.resolve(__dirname,'../../..'),saved];
  for(const candidate of candidates)if(isRoot(candidate))return candidate;
  const result=await dialog.showOpenDialog({title:'Choose your EDITH folder',message:'Select the folder containing EDITH’s installed models and Python environment.',properties:['openDirectory']});
  if(result.canceled){app.quit();return null;}
  const root=result.filePaths[0];if(!isRoot(root))throw new Error('This folder does not contain the installed EDITH runtime and active model.');
  fs.mkdirSync(app.getPath('userData'),{recursive:true});
  fs.writeFileSync(rootSettings(),JSON.stringify({root}));return root;
}
function trusted(contents){return !!window&&!window.isDestroyed()&&contents===window.webContents&&isLocal(contents.getURL());}
function savedSize(){
  try{
    const saved=JSON.parse(fs.readFileSync(styleSettings(),'utf8'));
    const width=Math.min(720,Math.max(64,Math.round(Number(saved.width))||360));
    const height=Math.min(800,Math.max(64,Math.round(Number(saved.height))||430));
    return {width,height};
  }catch{return {width:360,height:430};}
}
function configureSession(session){
  const grants=new Set();
  session.setPermissionCheckHandler((contents,permission)=>trusted(contents)&&permission==='media'&&grants.has('media'));
  session.setPermissionRequestHandler(async(contents,permission,callback,details)=>{
    if(!trusted(contents)||!isLocal(details.requestingUrl||contents.getURL()))return callback(false);
    if(permission!=='media')return callback(false);
    try{
      const result=await dialog.showMessageBox(window,{type:'question',title:'EDITH Pet',message:'Allow microphone access?',detail:'Voice input is processed on your laptop and is not recorded.',buttons:['Allow','Cancel'],defaultId:1,cancelId:1});
      const allow=result.response===0&&trusted(contents);if(allow)grants.add('media');callback(allow);
    }catch{callback(false);}
  });
  session.webRequest.onBeforeRequest((details,callback)=>{
    const url=new URL(details.url);callback({cancel:!['file:','data:','blob:','devtools:'].includes(url.protocol)&&!isLocal(details.url)});
  });
  session.webRequest.onCompleted(details=>{
    if(!isLocal(details.url))return;
    const route=new URL(details.url).pathname;
    if(['/v1/display/pair','/v1/workspaces'].includes(route)){
      log(`local pet ${route}: ${details.statusCode}`);
      if(smoke){
        if(route==='/v1/display/pair')smoke.paired=details.statusCode===200;
        if(route==='/v1/workspaces')smoke.workspacesLoaded=details.statusCode===200;
        if(details.statusCode>=400){smoke.error=`${route} returned ${details.statusCode}`;app.quit();}
        else if(smoke.paired&&smoke.workspacesLoaded)app.quit();
      }
    }
  });
  session.webRequest.onHeadersReceived((details,callback)=>{
    if(isLocal(details.url))callback({responseHeaders:{...details.responseHeaders,'Content-Security-Policy':["default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' data:; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"]}});
    else callback({});
  });
}
ipcMain.handle('pet:set-size',(event,{width,height})=>{
  if(!window||event.sender!==window.webContents||!event.senderFrame||!isLocal(event.senderFrame.url))return;
  const safeWidth=Math.min(720,Math.max(64,Math.round(Number(width))||360));
  const safeHeight=Math.min(800,Math.max(64,Math.round(Number(height))||430));
  window.setSize(safeWidth,safeHeight);
  fs.mkdirSync(app.getPath('userData'),{recursive:true});
  fs.writeFileSync(styleSettings(),JSON.stringify({width:safeWidth,height:safeHeight}));
});
ipcMain.handle('pet:quit',(event)=>{if(trusted(event.sender))app.quit();});
async function connect(){
  if(starting||quitting)return;starting=true;
  try{
    const owner=await runtime.start();if(quitting)return;log(`backend ${owner}`);if(smoke)smoke.backendOwnership=owner;
    const code=await runtime.pair();if(quitting)return;
    await window.loadURL(`${ORIGIN}/pet/index.html#pair=${encodeURIComponent(code)}`);log('EDITH pet window loaded');
    if(smoke&&!smokeTimer)smokeTimer=setTimeout(()=>{smoke.error='Pet pairing smoke timed out.';app.quit();},90000);
  }catch(error){fail(error);}finally{starting=false;}
}
async function launch(){
  const root=await findRoot();if(!root||quitting)return;runtime=new Runtime(root);
  const size=savedSize();
  window=new BrowserWindow({width:size.width,height:size.height,minWidth:64,minHeight:64,frame:false,transparent:true,resizable:false,alwaysOnTop:true,skipTaskbar:true,hasShadow:false,title:'EDITH Pet',show:false,icon:path.join(__dirname,'../build/icon.ico'),webPreferences:{preload:path.join(__dirname,'preload.cjs'),nodeIntegration:false,contextIsolation:true,sandbox:true,webSecurity:true,spellcheck:false,partition:'persist:edith-pet'}});
  configureSession(window.webContents.session);
  window.webContents.setWindowOpenHandler(()=>({action:'deny'}));
  window.webContents.on('will-navigate',(event,url)=>{if(!isLocal(url))event.preventDefault();});
  window.webContents.on('will-attach-webview',event=>event.preventDefault());
  window.webContents.on('render-process-gone',()=>log('pet renderer exited unexpectedly'));
  window.webContents.on('page-title-updated',event=>{event.preventDefault();window.setTitle('EDITH Pet');});
  Menu.setApplicationMenu(Menu.buildFromTemplate([{label:'EDITH Pet',submenu:[{label:'Reconnect',click:connect},{label:'Open logs',click:()=>require('electron').shell.openPath(path.join(root,'data'))},{type:'separator'},{role:'quit',label:'Quit EDITH Pet'}]},{label:'Edit',submenu:[{role:'undo'},{role:'redo'},{type:'separator'},{role:'cut'},{role:'copy'},{role:'paste'},{role:'selectAll'}]},{label:'View',submenu:[{role:'resetZoom'},{role:'zoomIn'},{role:'zoomOut'},{role:'togglefullscreen'}]}]));
  await connect();
  if(!quitting&&window&&!window.isDestroyed())window.show();
}
app.on('window-all-closed',()=>app.quit());
app.on('before-quit',event=>{
  if(quitting)return;event.preventDefault();quitting=true;
  clearTimeout(smokeTimer);
  Promise.resolve(runtime?.stop()).finally(async()=>{
    if(smoke&&runtime){
      smoke.backendHealthyAfterClose=await health();
      smoke.passed=smoke.paired&&smoke.workspacesLoaded&&!smoke.error&&(smoke.backendOwnership==='existing'||!smoke.backendHealthyAfterClose);
      const directory=path.join(runtime.root,'data','pet');fs.mkdirSync(directory,{recursive:true});
      fs.writeFileSync(path.join(directory,'smoke-latest.json'),JSON.stringify({...smoke,finishedAt:new Date().toISOString()},null,2));
    }
    app.quit();
  });
});