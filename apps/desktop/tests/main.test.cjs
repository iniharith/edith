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

// Exercise the production entry point against Electron's observable lifecycle,
// without opening windows, writing user settings, or launching the local model.
async function boot({installed = true, selection, messageBox} = {}) {
  const state = {windows: [], messages: [], runtimes: [], lockHeld: false, exited: false};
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
        setDisplayMediaRequestHandler(handler) { this.requestDisplay = handler; },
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
    ipcMain: {handle() {}},
    desktopCapturer: {async getSources() { return []; }},
    dialog: {
      async showOpenDialog() { return selection || {canceled: true, filePaths: []}; },
      async showMessageBox(parent, options) {
        state.messages.push(options);
        return messageBox ? messageBox(parent, options) : {response: 0};
      },
    },
  };
  const fakeFs = {
    readFileSync() { throw new Error('No saved installation'); },
    mkdirSync() {}, appendFileSync() {}, writeFileSync() {},
  };
  const dependencies = {
    electron,
    'node:fs': fakeFs,
    './runtime.cjs': {
      Runtime, ORIGIN: origin,
      isRoot: candidate => installed && Boolean(candidate),
      isLocal: url => { try { return new URL(url).origin === origin; } catch { return false; } },
      health: async () => true,
    },
  };
  vm.runInNewContext(mainSource, {
    require: name => Object.hasOwn(dependencies, name) ? dependencies[name] : require(name),
    __dirname: path.dirname(mainFile),
    process: {argv: ['EDITH.exe'], env: {}},
    URL, setTimeout, clearTimeout,
  }, {filename: mainFile});
  // A turn of the event loop drains the ready, launch, dialog, and quit promises.
  await new Promise(setImmediate);
  return {...state, state, app};
}

test('cancelling installation selection exits and releases the single-instance lock', async () => {
  const {state} = await boot({installed: false, selection: {canceled: true, filePaths: []}});
  assert.equal(state.exited, true);
  assert.equal(state.lockHeld, false);
  assert.equal(state.windows.length, 0);
  assert.equal(state.runtimes.length, 0);
  assert.equal(state.messages.length, 0);
});

test('invalid installation selection reports the failure then releases the instance lock', async () => {
  const {state} = await boot({installed: false, selection: {canceled: false, filePaths: ['C:/invalid']}});
  assert.equal(state.exited, true);
  assert.equal(state.lockHeld, false);
  assert.equal(state.windows.length, 0);
  assert.equal(state.runtimes.length, 0);
  assert.equal(state.messages.length, 1);
  assert.equal(state.messages[0].type, 'error');
  assert.match(state.messages[0].detail, /does not contain/);
});

test('a second launch restores and focuses the existing window without restarting its service', async () => {
  const {state, app} = await boot();
  assert.equal(state.windows.length, 1);
  const window = state.windows[0];
  assert.equal(new URL(window.webContents.getURL()).origin, origin);
  window.minimized = true;
  app.emit('second-instance');
  assert.equal(window.minimized, false);
  assert.equal(window.visible, true);
  assert.equal(window.focused, true);
  assert.equal(state.windows.length, 1);
  assert.equal(state.runtimes.length, 1);
  assert.equal(state.runtimes[0].starts, 1);
  assert.equal(state.runtimes[0].pairings, 1);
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
