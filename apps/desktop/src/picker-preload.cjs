const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('edithScreen',{list:()=>ipcRenderer.invoke('screen:list'),select:id=>ipcRenderer.invoke('screen:select',id)});
