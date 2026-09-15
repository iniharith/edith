'use strict';
const {app,BrowserWindow,Menu,dialog,ipcMain,desktopCapturer} = require('electron');
const path=require('node:path');
const fs=require('node:fs');
const {pathToFileURL}=require('node:url');
const {Runtime,ORIGIN,isLocal,isRoot,health}=require('./runtime.cjs');
let window=null,runtime=null,quitting=false,starting=false,picker=null,pick=null;
const smoke=process.argv.includes('--smoke-test')?{paired:false,workspacesLoaded:false}:null;
let smokeTimer=null;
const loadingFile=path.join(__dirname,'loading.html');
const pickerFile=path.join(__dirname,'picker.html');
const rootSettings=()=>path.join(app.getPath('userData'),'installation.json');
app.setName('EDITH');app.setAppUserModelId('local.edith.desktop');
app.commandLine.appendSwitch('disable-background-networking');
if(!app.requestSingleInstanceLock()){app.quit();}else{
  app.on('second-instance',()=>{if(window){if(window.isMinimized())window.restore();window.show();window.focus();log('existing window focused');}});
  app.whenReady().then(launch).catch(fail);
}
function log(message){const directory=path.join(app.getPath('userData'),'logs');fs.mkdirSync(directory,{recursive:true});fs.appendFileSync(path.join(directory,'desktop.log'),`${new Date().toISOString()} ${message}\n`);}
async function fail(error){
  log(`error: ${error.message}`);
  if(smoke){smoke.error=error.message;app.quit();return;}
  const parent=window&&!window.isDestroyed()?window:undefined;
  if(!quitting)await dialog.showMessageBox(parent,{type:'error',title:'EDITH',message:'EDITH could not connect.',detail:error.message,buttons:['Close']});
  // A failed installation selection has no window to close and must release the instance lock.
  if(!parent)app.quit();
}
async function findRoot(){
  let saved='';try{saved=JSON.parse(fs.readFileSync(rootSettings(),'utf8')).root;}catch{}
  const portable=process.env.PORTABLE_EXECUTABLE_DIR;
  const candidates=[portable,portable&&path.resolve(portable,'../../..'),path.dirname(app.getPath('exe')),path.resolve(__dirname,'../../..'),saved,path.join(app.getPath('documents'),'edith')];
  for(const candidate of candidates)if(isRoot(candidate))return candidate;
  const result=await dialog.showOpenDialog({title:'Choose your EDITH folder',message:'Select the folder containing EDITH’s installed models and Python environment.',properties:['openDirectory']});
  if(result.canceled){app.quit();return null;}
  const root=result.filePaths[0];if(!isRoot(root))throw new Error('This folder does not contain the installed EDITH runtime and active model.');
  fs.mkdirSync(app.getPath('userData'),{recursive:true});
  fs.writeFileSync(rootSettings(),JSON.stringify({root}));return root;
}
function trusted(contents){return !!window&&!window.isDestroyed()&&contents===window.webContents&&isLocal(contents.getURL());}
function cancelPicker(){if(pick){const pending=pick;pick=null;pending.callback({});}if(picker&&!picker.isDestroyed())picker.close();picker=null;}
function configureSession(session){
  const grants=new Set();
  session.setPermissionCheckHandler((contents,permission,origin)=>trusted(contents)&&isLocal(origin)&&(permission==='display-capture'||(permission==='media'&&grants.has('media'))));
  session.setPermissionRequestHandler(async(contents,permission,callback,details)=>{
    if(!trusted(contents)||!isLocal(details.requestingUrl||contents.getURL()))return callback(false);
    if(permission==='display-capture')return callback(true);
    if(permission!=='media')return callback(false);
    try{
      const result=await dialog.showMessageBox(window,{type:'question',title:'EDITH',message:'Allow camera or microphone access?',detail:'EDITH uses the devices you turn on in this window. Processing stays on your laptop.',buttons:['Allow','Cancel'],defaultId:1,cancelId:1});
      const allow=result.response===0&&trusted(contents);if(allow)grants.add('media');callback(allow);
    }catch{callback(false);}
  });
  session.setDisplayMediaRequestHandler(async(request,reply)=>{
    let replied=false;const callback=streams=>{if(!replied){replied=true;reply(streams);}};
    if(!request.userGesture||!request.videoRequested||!isLocal(request.securityOrigin)||request.frame!==window?.webContents.mainFrame||pick)return callback({});
    try{
      const sources=await desktopCapturer.getSources({types:['screen','window'],thumbnailSize:{width:0,height:0}});
      if(!trusted(window?.webContents))return callback({});
      pick={sources,callback,frame:request.frame};
      picker=new BrowserWindow({parent:window,modal:true,width:520,height:520,title:'Share with EDITH',autoHideMenuBar:true,backgroundColor:'#131314',webPreferences:{preload:path.join(__dirname,'picker-preload.cjs'),nodeIntegration:false,contextIsolation:true,sandbox:true}});
      picker.webContents.setWindowOpenHandler(()=>({action:'deny'}));
      picker.webContents.on('will-navigate',event=>event.preventDefault());
      picker.on('closed',()=>{picker=null;if(pick){const pending=pick;pick=null;pending.callback({});}});
      await picker.loadFile(pickerFile);
    }catch{if(pick)cancelPicker();else callback({});}
  });
  session.webRequest.onBeforeRequest((details,callback)=>{
    const url=new URL(details.url);callback({cancel:!['file:','data:','blob:','devtools:'].includes(url.protocol)&&!isLocal(details.url)});
  });
  session.webRequest.onCompleted(details=>{
    if(!isLocal(details.url))return;
    const route=new URL(details.url).pathname;
    if(['/v1/display/pair','/v1/workspaces'].includes(route)){
      log(`local display ${route}: ${details.statusCode}`);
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
ipcMain.handle('screen:list',event=>{
  if(!picker||event.sender!==picker.webContents||event.senderFrame.url!==pathToFileURL(pickerFile).href||!pick)return [];
  return pick.sources.map(source=>({id:source.id,name:source.name}));
});
ipcMain.handle('screen:select',(event,id)=>{
  if(!picker||event.sender!==picker.webContents||event.senderFrame.url!==pathToFileURL(pickerFile).href||!pick)return;
  const pending=pick;const source=pending.sources.find(item=>item.id===id);
  if(!source||pending.frame!==window?.webContents.mainFrame)return cancelPicker();
  pick=null;pending.callback({video:source});picker.close();
});
async function connect(){
  if(starting||quitting)return;starting=true;
  try{await window.loadFile(loadingFile);const owner=await runtime.start();if(quitting)return;log(`backend ${owner}`);if(smoke)smoke.backendOwnership=owner;const code=await runtime.pair();if(quitting)return;await window.loadURL(`${ORIGIN}/#pair=${encodeURIComponent(code)}`);log('EDITH window loaded');}
  catch(error){fail(error);}finally{starting=false;}
}
async function launch(){
  const root=await findRoot();if(!root||quitting)return;runtime=new Runtime(root);
  if(smoke)smokeTimer=setTimeout(()=>{smoke.error='Desktop pairing smoke timed out.';app.quit();},90000);
  window=new BrowserWindow({width:1280,height:900,minWidth:520,minHeight:560,title:'EDITH',backgroundColor:'#131314',autoHideMenuBar:true,icon:path.join(__dirname,'../build/icon.ico'),webPreferences:{nodeIntegration:false,contextIsolation:true,sandbox:true,webSecurity:true,spellcheck:false,partition:'persist:edith'}});
  configureSession(window.webContents.session);
  window.webContents.setWindowOpenHandler(()=>({action:'deny'}));
  window.webContents.on('will-navigate',(event,url)=>{if(!isLocal(url))event.preventDefault();});
  window.webContents.on('will-attach-webview',event=>event.preventDefault());
  window.webContents.on('render-process-gone',()=>log('renderer exited unexpectedly'));
  window.webContents.on('page-title-updated',event=>{event.preventDefault();window.setTitle('EDITH');});
  Menu.setApplicationMenu(Menu.buildFromTemplate([{label:'EDITH',submenu:[{label:'Reconnect',click:connect},{label:'Open logs',click:()=>require('electron').shell.openPath(path.join(root,'data'))},{type:'separator'},{role:'quit',label:'Quit EDITH'}]},{label:'Edit',submenu:[{role:'undo'},{role:'redo'},{type:'separator'},{role:'cut'},{role:'copy'},{role:'paste'},{role:'selectAll'}]},{label:'View',submenu:[{role:'resetZoom'},{role:'zoomIn'},{role:'zoomOut'},{role:'togglefullscreen'}]}]));
  await connect();
}
app.on('window-all-closed',()=>app.quit());
app.on('before-quit',event=>{
  if(quitting)return;event.preventDefault();quitting=true;cancelPicker();
  clearTimeout(smokeTimer);
  Promise.resolve(runtime?.stop()).finally(async()=>{
    if(smoke&&runtime){
      smoke.backendHealthyAfterClose=await health();
      smoke.passed=smoke.paired&&smoke.workspacesLoaded&&!smoke.error&&(smoke.backendOwnership==='existing'||!smoke.backendHealthyAfterClose);
      const directory=path.join(runtime.root,'data','desktop');fs.mkdirSync(directory,{recursive:true});
      fs.writeFileSync(path.join(directory,'smoke-latest.json'),JSON.stringify({...smoke,finishedAt:new Date().toISOString()},null,2));
    }
    app.quit();
  });
});
