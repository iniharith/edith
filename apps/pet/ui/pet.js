'use strict';
const $ = id => document.getElementById(id);
const STYLES = {character: {width: 360, height: 430}, orb: {width: 320, height: 340}, dot: {width: 150, height: 210}};
let style = 'character', soundOn = false, connected = false, busy = false, workspace = '', conversation = null;
const mic = {armed: false, active: false, context: null, processor: null, stream: null, chunks: [], count: 0, peak: 0, generation: 0};
const HINTS = {idle: () => connected ? 'Hold ◉ to talk · tap ✎ to type' : 'Open the EDITH app to connect', listening: 'Release ◉ to send', thinking: 'EDITH is thinking…', speaking: '…', disconnected: 'EDITH is offline — open the EDITH app first'};
function state(name) { document.body.dataset.state = name; $('hint').textContent = typeof HINTS[name] === 'function' ? HINTS[name]() : (HINTS[name] || ''); }
function setStyle(mode) {
  for (const key of Object.keys(STYLES)) document.body.classList.remove('mode-' + key);
  document.body.classList.add('mode-' + mode);
  style = mode;
  try { localStorage.setItem('edith-pet-style', mode); } catch {}
  const size = STYLES[mode];
  if (typeof window.pet?.setSize === 'function') window.pet.setSize(size.width, size.height);
}
async function api(path, body, method = 'POST', signal) {
  const binary = body instanceof ArrayBuffer;
  const result = await fetch(path, {method, signal, credentials: 'same-origin', headers: {'Content-Type': binary ? 'application/octet-stream' : 'application/json'}, body: body === undefined ? undefined : binary ? body : JSON.stringify(body)});
  if (!result.ok) {
    let detail = await result.text();
    try { detail = JSON.parse(detail).detail || detail; } catch {}
    throw new Error(String(detail).slice(0, 300));
  }
  return result.json();
}
function bubble(text, options = {}) {
  const box = $('bubble');
  $('bubbleText').textContent = text;
  box.classList.toggle('user', !!options.user);
  box.classList.toggle('error', !!options.error);
  box.hidden = false;
  document.body.classList.toggle('interacting', false);
  clearTimeout(bubble._timer);
  bubble._timer = setTimeout(() => { if (document.body.dataset.state !== 'thinking') box.hidden = true; }, 6000);
}
function speak(text) {
  if (!soundOn || !('speechSynthesis' in window)) return;
  speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = /\b(dan|ialah|untuk|fail|boleh|saya)\b/i.test(text) ? 'ms-MY' : 'en-US';
  const localVoice = speechSynthesis.getVoices().find(voice => voice.localService && voice.lang.startsWith(utterance.lang.slice(0, 2)));
  if (!localVoice) return;
  utterance.voice = localVoice;
  utterance.onstart = () => state('speaking');
  utterance.onend = utterance.onerror = () => { if (!busy) state('idle'); };
  speechSynthesis.speak(utterance);
}
let hostedVoiceTimer = null;
function working(value) { busy = value; }
async function ask(text) {
  if (!connected || busy) return;
  working(true); state('thinking'); $('bubbleText').textContent = ''; $('bubble').hidden = false;
  try {
    const result = await api('/v1/chat', {message: text, workspace, retain_memory: false, learn: false, allow_network: false, allow_computer: false, conversation_id: conversation});
    conversation = result.conversation_id || conversation;
    bubble(result.content);
    state('speaking');
    speak(result.content);
    clearTimeout(hostedVoiceTimer);
    hostedVoiceTimer = setTimeout(() => { if (!busy) state('idle'); }, 2600);
  } catch (error) {
    state('idle'); bubble(error.message, {error: true});
  } finally { working(false); }
}
async function connect() {
  state('thinking');
  try {
    const data = await api('/v1/workspaces', undefined, 'GET');
    const paths = data.workspaces || [];
    if (!paths.length) throw new Error('No approved workspace is configured.');
    connected = true; workspace = paths[0];
    document.body.dataset.connected = 'true'; $('retry').hidden = true;
    const select = $('ws');
    select.replaceChildren(...paths.map(p => { const option = document.createElement('option'); option.value = p; option.textContent = p; return option; }));
    select.value = workspace; $('wsWrap').hidden = paths.length < 2;
    select.onchange = () => { workspace = select.value; };
    state('idle');
    bubble('Hi! I’m EDITH. Hold ◉ to talk, or tap ✎ to type.');
  } catch (error) {
    connected = false; document.body.dataset.connected = 'false'; $('retry').hidden = false;
    state('disconnected');
    bubble(error.message, {error: true});
  }
}
function stopRing() { $('mic').classList.remove('active', 'hold'); }
async function micStart() {
  if (!connected) return bubble('Connect EDITH first.', {error: true});
  if (mic.active) return;
  const generation = ++mic.generation;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true}, video: false});
    if (!mic.armed || generation !== mic.generation) { stream.getTracks().forEach(track => track.stop()); return; }
    const context = new AudioContext({sampleRate: 16000});
    await context.resume();
    if (context.sampleRate !== 16000) throw new Error('This display cannot capture 16 kHz audio.');
    const source = context.createMediaStreamSource(stream), gain = context.createGain();
    const processor = context.createScriptProcessor(4096, 1, 1);
    gain.gain.value = 0;
    source.connect(processor); processor.connect(gain); gain.connect(context.destination);
    mic.context = context; mic.processor = processor; mic.stream = stream;
    mic.active = true; mic.chunks = []; mic.count = 0; mic.peak = 0;
    processor.onaudioprocess = event => {
      if (!mic.active) return;
      const samples = event.inputBuffer.getChannelData(0); let sum = 0;
      for (const sample of samples) sum += sample * sample;
      const level = Math.sqrt(sum / samples.length);
      const pcm = new Int16Array(samples.length);
      for (let i = 0; i < samples.length; i++) pcm[i] = Math.max(-1, Math.min(1, samples[i])) * 32767;
      mic.chunks.push(pcm); mic.count += pcm.length;
      if (level > mic.peak) mic.peak = level;
      if (mic.count >= 960000) void micEnd();
    };
    $('mic').classList.add('active', 'hold'); state('listening'); bubble('Listening…');
  } catch (error) {
    stopRing(); state('idle'); bubble('Mic unavailable: ' + error.message, {error: true});
  }
}
async function micEnd() {
  const generation = mic.generation;
  mic.armed = false;
  if (!mic.active) return;
  mic.active = false; stopRing();
  const stream = mic.stream, context = mic.context, processor = mic.processor;
  mic.stream = mic.context = mic.processor = null;
  stream?.getTracks().forEach(track => track.stop());
  processor?.disconnect();
  if (context && context.state !== 'closed') try { await context.close(); } catch {}
  if (generation !== mic.generation) return;
  const chunks = mic.chunks, count = mic.count, peak = mic.peak;
  mic.chunks = []; mic.count = 0; mic.peak = 0;
  if (count < 14000 || peak < .006) { state(busy ? 'thinking' : 'idle'); if (peak >= .006) bubble('Too short. Hold ◉ and speak a full sentence.'); return; }
  const all = new Int16Array(count); let offset = 0;
  for (const chunk of chunks) { all.set(chunk, offset); offset += chunk.length; }
  const bytes = new Uint8Array(all.buffer.slice(0));
  state('thinking'); $('bubbleText').textContent = ''; $('bubble').hidden = false;
  try {
    const result = await api('/v1/live/transcribe', bytes.buffer, 'POST');
    if (generation !== mic.generation) return;
    if (!result.text) { state('idle'); bubble('Didn’t catch that. Try again or tap ✎ to type.'); return; }
    await ask(result.text);
  } catch (error) { if (generation === mic.generation) { state('idle'); bubble(error.message, {error: true}); } }
}
const micButton = $('mic');
micButton.addEventListener('pointerdown', event => { mic.armed = true; micButton.setPointerCapture(event.pointerId); void micStart(); });
micButton.addEventListener('pointerup', () => { mic.armed = false; if (mic.active) void micEnd(); });
micButton.addEventListener('pointercancel', () => { mic.armed = false; if (mic.active) void micEnd(); });
window.addEventListener('blur', () => { if (mic.active) void micEnd(); });
document.addEventListener('visibilitychange', () => { if (document.hidden && mic.active) void micEnd(); });
$('textBtn').onclick = () => {
  const panel = $('panel');
  panel.hidden = !panel.hidden;
  document.body.classList.toggle('interacting', !panel.hidden);
  $('styleMenu').hidden = true;
  if (!panel.hidden) { $('input').focus(); } else { mic.armed = false; }
};
$('send').onclick = () => sendText();
$('input').addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); sendText(); } });
async function sendText() {
  const text = $('input').value.trim();
  if (!text || !connected) return;
  $('input').value = ''; $('panel').hidden = true; document.body.classList.remove('interacting');
  await ask(text);
}
$('styleBtn').onclick = () => {
  const menu = $('styleMenu');
  menu.hidden = !menu.hidden;
  document.body.classList.toggle('interacting', !menu.hidden);
  if (menu.hidden) mic.armed = false;
};
for (const button of document.querySelectorAll('.style-menu [data-style]')) button.onclick = () => { setStyle(button.dataset.style); $('styleMenu').hidden = true; document.body.classList.remove('interacting'); };
$('soundBtn').onclick = () => { soundOn = !soundOn; $('soundBtn').setAttribute('aria-pressed', String(soundOn)); $('soundBtn').classList.toggle('active', soundOn); if (!soundOn) window.speechSynthesis?.cancel(); };
$('closeBtn').onclick = () => { if (typeof window.pet?.quit === 'function') window.pet.quit(); };
$('retry').onclick = () => void connect();
document.addEventListener('keydown', event => { if (event.key === 'Escape') { $('panel').hidden = true; $('styleMenu').hidden = true; document.body.classList.remove('interacting'); } });
(async function boot() {
  const query = new URLSearchParams(location.search);
  try { style = query.get('style') || localStorage.getItem('edith-pet-style') || 'character'; } catch {}
  if (!STYLES[style]) style = 'character';
  setStyle(style);
  const code = new URLSearchParams(location.hash.slice(1)).get('pair');
  if (code) {
    history.replaceState(null, '', location.pathname);
    try { await api('/v1/display/pair', {code}); } catch (error) { bubble(error.message, {error: true}); }
  }
  await connect();
})();