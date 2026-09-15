'use strict';

const {test} = require('node:test');
const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const mainFile = path.resolve(__dirname, '../src/main.cjs');
const mainSource = fs.readFileSync(mainFile, 'utf8');
const origin = 'http://127.0.0.1:8765';

// Exercise the pet entry point against Electron's observable lifecycle without
// opening windows, writing user settings, or launching the local model.
async function boot({installed = true, selection, messageBox, savedStyle} = {}) {
  const state = {windows: [], messages: [], runtimes: [], handlers: {}, sizes: [], writes: [], lockHeld: false, exited: false};
  const app = new EventEmitter();
  app.setName = app.setAppUserModelId = () => {};
  app.commandLine = {appendSwitch() {}};
  app.getPath = name => path.join('C:/mock-edith', name);
  app.requestSingleInstanceLock = () => (state.lockHeld = true);
  app.whenReady = () => Promise.resolve();
  app.quit = () => {
    const event = {defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }};
    app.emit('before-quit', event);
    if (!event.defaultPrevented) {
      state.lockHeld = false;
      state.exited = true;
    }
  };

  class BrowserWindow extends EventEmitter {
    constructor(options) {
      super();
      this.options = options;
      this.destroyed = false;
      this.minimized = false;
      this.visible = false;
      this.focused = false;
      const session = {
        setPermissionCheckHandler(handler) { this.checkPermission = handler; },
        setPermissionRequestHandler(handler) { this.requestPermission = handler; },
        webRequest: {onBeforeRequest() {}, onCompleted() {}, onHeadersReceived() {}},
      };
      this.webContents = Object.assign(new EventEmitter(), {
        session,
        url: '',
        getURL() { return this.url; },
        setWindowOpenHandler() {},
        mainFrame: {},
      });
      state.windows.push(this);
    }
    isDestroyed() { return this.destroyed; }
    isMinimized() { return this.minimized; }
    restore() { this.minimized = false; }
    show() { this.visible = true; }
    focus() { this.focused = true; }
    setTitle() {}
    setSize(width, height) { state.sizes.push({width, height}); }
    async loadFile(file) { this.webContents.url = require('node:url').pathToFileURL(file).href; }
    async loadURL(url) { this.webContents.url = url; }
  }

  class Runtime {
    constructor(root) {
      this.root = root;
      this.starts = 0;
      this.pairings = 0;
      state.runtimes.push(this);
    }
    async start() { this.starts++; return 'existing'; }
    async pair() { this.pairings++; return 'a'.repeat(43); }
    async stop() { this.stopped = true; }
  }

  const electron = {
    app, BrowserWindow,
    Menu: {buildFromTemplate: value => value, setApplicationMenu() {}},
    ipcMain: {handle(name, handler) { state.handlers[name] = handler; }},
    dialog: {
      async showOpenDialog() { return selection || {canceled: true, filePaths: []}; },
      async showMessageBox(parent, options) {
        state.messages.push(options);
        return messageBox ? messageBox(parent, options) : {response: 0};
      },
    },
  };
  const fakeFs = {
    readFileSync(name) {
      if (name.includes('pet-style.json')) {
        if (!savedStyle) throw new Error('No saved style');
        return savedStyle;
      }
      throw new Error('No saved installation');
    },
    mkdirSync() {},
    appendFileSync() {},
    writeFileSync(name, contents) { state.writes.push([name, contents]); },
  };
  const dependencies = {
    electron,
    'node:fs': fakeFs,
    './pet-runtime.cjs': {
      Runtime, ORIGIN: origin,
      isRoot: candidate => installed && Boolean(candidate),
      isLocal: url => { try { return new URL(url).origin === origin; } catch { return false; } },
      health: async () => true,
    },
  };
  vm.runInNewContext(mainSource, {
    require: name => Object.hasOwn(dependencies, name) ? dependencies[name] : require(name),
    __dirname: path.dirname(mainFile),
    process: {argv: ['EDITH-Pet.exe'], env: {}},
    URL, setTimeout, clearTimeout,
  }, {filename: mainFile});
  await new Promise(setImmediate);
  return {...state, state, app};
}

test('cancelling installation selection exits and releases the single-instance lock', async () => {
  const {state} = await boot({installed: false, selection: {canceled: true, filePaths: []}});
  assert.equal(state.exited, true);
  assert.equal(state.lockHeld, false);
  assert.equal(state.windows.length, 0);
  assert.equal(state.runtimes.length, 0);
});

test('application boots a frameless, always-on-top pet window and loads the paired pet page', async () => {
  const {state} = await boot();
  assert.equal(state.windows.length, 1);
  const window = state.windows[0];
  assert.equal(window.options.frame, false);
  assert.equal(window.options.transparent, true);
  assert.equal(window.options.alwaysOnTop, true);
  assert.equal(window.options.skipTaskbar, true);
  assert.equal(window.options.resizable, false);
  assert.equal(state.runtimes.length, 1);
  assert.equal(state.runtimes[0].starts, 1);
  assert.equal(state.runtimes[0].pairings, 1);
  const url = new URL(window.webContents.getURL());
  assert.equal(url.origin, origin);
  assert.match(url.pathname, /\/pet\/index\.html$/);
  assert.match(url.hash, /#pair=a+$/);
});

test('a saved pet style sizes the window on launch', async () => {
  const {state} = await boot({savedStyle: '{"width":150,"height":210}'});
  assert.equal(state.windows[0].options.width, 150);
  assert.equal(state.windows[0].options.height, 210);
});

test('pet:set-size is ignored from an untrusted sender', async () => {
  const {state} = await boot();
  await state.handlers['pet:set-size']({sender: {}, senderFrame: {url: 'https://evil.example/'}}, {width: 10, height: 10});
  assert.deepEqual(state.sizes, []);
  assert.equal(state.writes.length, 0);
});

test('pet:set-size resizes and persists only from the pet renderer', async () => {
  const {state} = await boot();
  const window = state.windows[0];
  await state.handlers['pet:set-size']({sender: window.webContents, senderFrame: {url: origin + '/pet/index.html'}}, {width: 150, height: 210});
  assert.deepEqual(state.sizes, [{width: 150, height: 210}]);
  assert.equal(state.writes.length, 1);
  assert.equal(JSON.parse(state.writes[0][1]).width, 150);
});

test('pet:quit is honoured only from the pet renderer', async () => {
  const {state} = await boot();
  const window = state.windows[0];
  state.handlers['pet:quit']({sender: {}});
  await new Promise(setImmediate);
  assert.equal(state.exited, false);
  state.handlers['pet:quit']({sender: window.webContents});
  await new Promise(setImmediate);
  assert.equal(state.exited, true);
});

test('a rejected media permission dialog denies once and does not retain a grant', async () => {
  const {state} = await boot({messageBox: async () => { throw new Error('Window closed'); }});
  const contents = state.windows[0].webContents;
  const session = contents.session;
  const decisions = [];
  await session.requestPermission(contents, 'media', value => decisions.push(value), {requestingUrl: origin});
  assert.deepEqual(decisions, [false]);
  assert.equal(session.checkPermission(contents, 'media', origin), false);
  assert.equal(state.messages.length, 1);
  assert.equal(state.exited, false);
});