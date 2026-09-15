'use strict';
document.getElementById('cancel').onclick=()=>window.close();
window.edithScreen.list().then(sources=>{
 const list=document.getElementById('sources');
 for(const source of sources){const button=document.createElement('button');button.textContent=source.name;button.onclick=()=>{button.disabled=true;window.edithScreen.select(source.id)};list.append(button)}
 if(!sources.length)list.textContent='No shareable screens or windows are available.';
});
