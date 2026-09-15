'use strict';
const {contextBridge, ipcRenderer} = require('electron');
contextBridge.exposeInMainWorld('pet', {
  setSize: (width, height) => ipcRenderer.invoke('pet:set-size', {width, height}),
  quit: () => ipcRenderer.invoke('pet:quit'),
});