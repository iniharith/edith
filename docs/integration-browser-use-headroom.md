# Optional browser-use browser backend and headroom observation compression

Two opt-in, default-off integrations implemented for `HANDOFF-browser-use-headroom.md`.
Both are fully optional: the default install and current behavior are unchanged.

## Browser Use backend (`EDITH_BROWSER_PROVIDER=browser_use`)

Install: `pip install -e ".[automation-browser-use]"` (only needed in the environment
where you want this backend). The main `.venv` does not need it.

Run: `EDITH_BROWSER_PROVIDER=browser_use edith-server` (or any process that builds
`AutomationTools`). Default is `playwright`; set the value back to `playwright` to
roll back. `EDITH_AUTOMATION=false` disables all browser/desktop tools as before.

### What it uses (and what it deliberately does not)

- `browser_use.browser.session.BrowserSession` drives a fresh local headless Edge
  (`channel="msedge"`). It is imported **lazily** inside `_start`; without the
  optional dependency every browser tool raises `ToolError` exactly like the
  Playwright backend does.
- Only browser-use's low-level interaction facilities are used. The `Agent`,
  `ChatBrowserUse`, and any cloud-LLM code path are never imported, so no hosted
  model can be silently selected.
- Before `BrowserSession` is created EDITH forces `BROWSER_USE_DISABLE_EXTENSIONS=1`,
  `ANONYMIZED_TELEMETRY=False` (so the package cannot phone home before we opt in),
  and `BROWSER_USE_CLOUD_SYNC=False` via **direct assignment** (not `setdefault`, so
  an already-enabled environment variable is overridden too). The env is set with
  `os.environ.__setitem__` **before** `importlib.import_module` of
  `browser_use.browser.session`; a unit test monkeypatches the import to capture the
  environment at import time and proves the flags are False.
- The session is configured with `accept_downloads=False`,
  `auto_download_pdfs=False` (browser-use defaults downloads and PDFs to on — EDITH
  overrides both), and `enable_default_extensions=False`.
- Only browser-use's low-level interaction facilities are used. The `Agent`,
  `ChatBrowserUse`, and any cloud-LLM code path are never imported, so no hosted
  model can be silently selected.

### Enforcement model (defense-in-depth, authority stays in EDITH)

1. `public_web_url` / `resolve_public_url` are reused verbatim before any navigation
   (same rejection rules: schemes, credentials, ports, `localhost`/`.local`/
   `.internal`, non-global IPs, unresolvable hostnames).
2. **CDP per-request guard** (the browser-use equivalent of the Playwright backend's
   `context.route("**/*")`): `Fetch.enable` with `patterns=[{"urlPattern": "*"}]`
   pauses every HTTP(S) request at the CDP layer **before it reaches the network** —
   subresources, preflight redirects, and download requests included. Each paused
   request is routed through the same `public_web_url` / `resolve_public_url`
   decision; private or local destinations are failed with `BlockedByClient`, so the
   byte never leaves EDITH. A guard keeper watches for `BrowserSession` CDP
   reconnects (which internally replace the root client and silently drop the
   interceptor) and re-arms it whenever the root client identity changes.
3. **WebSockets are refused before they are created**: CDP has no pre-flight
   interception for `ws`/`wss` handshakes, so EDITH removes `window.WebSocket` in
   every document (including future navigations) via
   `Page.addScriptToEvaluateOnNewDocument`, matching the Playwright backend's
   `route_web_socket` close semantics. A unit test asserts `ws://` requests also
   fail the static guard.
4. `browser_read` re-validates the **current** page URL on every read, so redirects
   that drift to `http://127.0.0.1/...` or `*.local` are caught before their content
   is presented to the model (even if a redirect somehow reached the network).
5. `browser_click` re-validates the resolved `href` of the selected link (absolute,
   via `urljoin`), matching the Playwright backend's behavior of rejecting
   `javascript:`/`mailto:`/private links.
6. browser-use's `SecurityWatchdog` (`prohibited_domains`) is a second layer that
   blocks local hostnames at navigation time. It matches by hostname only and only
   covers top-level navigation, so it is **backup**, never the authority.
7. Stale-target detection: target records store the DOM node hash and the snapshot
   URL; interacting when the URL changed or the element hash changed raises
   `ToolError` and forces `browser_read` again.

### Observable surface is identical

`browser_open`, `browser_read`, `browser_click`, `browser_fill`, `browser_close`
return the same JSON as the Playwright controller (`url`, `title`, `text` capped at
16 000 chars, `targets` capped at 200 with `{target_id, tag, type, text, href,
disabled, editable}`). Password and file inputs are never exposed; buttons,
anchors, inputs, textareas, selects, `[role=button]` and `[contenteditable]` are.
The browser-use / Playwright choice is invisible to the model and the broker.

### Live behavior verified (Windows, Edge, CDP)

`open -> target list -> click anchor -> URL changed -> read -> fill` passes
end-to-end against a real headless Edge driven over CDP
(`EDITH_TEST_BROWSER_USE=1`).

The non-bypassing enforcement test
`test_live_enforcement_never_reaches_forbidden_destinations` runs a real EDITH
browser session against two local loopback servers: server A serves the harness
page, server B is a forbidden recorder (EDITH's URL policy is patched to allow only
the harness page origin, exactly as production allows only the opened page). The
page contains `<img>`, `fetch()`, a `WebSocket`, and a redirect link to B. The test
asserts **no** subresource, WebSocket handshake, or `302`-redirect request ever
reaches server B's recorder, and that form filling still works with a document
allowlist. Expected: interception happens at the CDP layer (img + fetch + redirect
blocked pre-flight), WebSockets are refused by the `window.WebSocket` patch, and
clicks that abort a forbidden navigation surface as `ToolError` — the plain-loopback
form of the test covers this at deterministic speed. All 44 tests in
`tests/test_browser_use_backend.py` pass in the combined venv with
`EDITH_TEST_BROWSER_USE=1`; the live test stays gated (skipped) in normal runs.

## Headroom observation compression (`EDITH_OBSERVATION_COMPRESSION=true`)

Install: `pip install -e ".[headroom]"`.

Run: `EDITH_OBSERVATION_COMPRESSION=true EDITH_OBSERVATION_COMPRESSION_MIN_CHARS=6000
edith-server`. Roll back by unsetting the flag (or `=false`). `min_chars` is the
observation length below which nothing is compressed.

### What is compressed, what is not

- Only the serialized **structured tool result** appended as the model-facing
  observation in `Agent._record_tool_result`. System instructions, user request,
  action schemas, controller verification guidance, permission wording, and the
  untrusted-content wrapper text are never compressed.
- The controller's verification and grading still operate on the original
  `StructuredToolResult` object and the full trace entry (`session.trace` keeps
  `result.model_dump()` byte-for-byte).
- Compression happens in `asyncio.to_thread` with headroom imported lazily; the
  headroom venv/package is only needed when the flag is on.

### Retention and bounded retrieval

- Original text is stored keyed by a random `secrets.token_hex(8)` key in a
  per-task store (`ObservationStore`) with default bounds: 24 entries, 4 MB per
  task, 16 MB globally, LRU eviction per task and across tasks.
- The model-facing message carries the key plus char counts:
  `<observations_compressed key=... original_chars=... compressed_chars=...>`.
- `Agent.retrieve_observation(task_id, key)` returns the exact original for the
  task if it has not been evicted. Keys are task-scoped: one task cannot read
  another task's originals.
- headroom's own CCR/`ccr_key` cache is disabled (`ccr_enabled=False`); EDITH owns
  retention so it stays bounded and task-scoped.
- Any failure (headroom missing, exception, no meaningful savings, or store
  overflow) returns the original text unchanged. Nothing is ever compressed when
  the store cannot also retain its original.

### Measured results (isolated venv, headroom-ai 0.37.0, offline, Gemma tokenizer)

| sample | chars | gemma tokens | char savings | token savings | latency | peak mem |
| --- | --- | --- | --- | --- | --- | --- |
| `run_command` pytest stdout+stderr (14.9 kB) | 14,889 | 7,869 | 69.1% | 70.4% | 14 ms | 0.4 MiB |
| browser observation JSON (74 kB) | 74,000 | 16,164 | 47.5% | 34.8% | 213 ms | 2.2 MiB |

Retrieval returned the exact original in both cases; short observations are
passed through unmodified. Reproduce with:

`python scripts/benchmark_observation_compression.py --gemma-tokenizer
models/base/gemma-4-E2B-it/tokenizer.json`

### Combined isolated-env live validation (`scripts/validate_combined_live.py`)

Runs the real EDITH agent loop + broker + confirmation flow (real `approve`/
`resume`), the hardened browser-use backend, real headroom compression and
ObservationStore retrieval with the real Gemma tokenizer, and measures latency,
process RSS, compressor peak memory, and savings. Reproduce:

`python scripts/validate_combined_live.py --parts all` (or `--parts agent` /
`--parts compression`) in the combined venv with `PYTHONPATH` pointing at `src`.

- Part B measurements match the benchmark table above (run_command sample: 69.1%
  char / 70.4% token savings, 14 ms, 0.4 MiB compressor peak; exact retrieval;
  small samples passed through).
- The `--model` default is `edith-local:latest` (Ollama; the environment's
  registered Modelfile builds it FROM `qwen2.5vl:3b`, not the default
  gemma-4-E2B-it + adapter — recorded so nobody reads the base-model identity wrong).
- Part A (real-model live browser session) is **environment-flaky**: one successful
  run (49 s, ended in an honest model format-failure because qwen2.5vl emitted an
  extra JSON field EDITH strictly rejects), then repeated CDP WebSocket drops +
  reconnect wedges inside browser-use 0.13.10 that defeat asyncio timeouts (a
  blocked main-thread CDP call). This is upstream flake, observed identically with
  and without EDITH's guard keeper; the deterministic non-bypassing enforcement
  harness above covers the same enforcement paths reliably.

## Tests

- `tests/test_observations.py`: pass-through (disabled / below threshold / engine
  failure / no savings / missing headroom), wrapping, task-scoped retrieval, store
  bounds and eviction. No headroom needed.
- `tests/test_browser_use_backend.py`: env-before-import ordering (monkeypatched
  import captures the flags), direct-assignment override, URL policy reuse, static +
  async destination guard tables (loopback/private/`forged decimal IP`/`ws` blocked,
  non-web schemes passed, public IPs pending DNS), Fetch.requestPaused handler
  routing (private and `ws` → `BlockedByClient`, others → continue), the
  reconnect-aware guard keeper (re-arms `Fetch.enable` + handler when the root
  client identity changes), target shapes and caps, redirect/`href` rejection, stale
  page / changed element / disabled / stop checks, fill guards, cleanup, provider
  wiring. Mocked; no browser dependency (the `EDITH` telemetry/cloud sync flags are
  forced off before import, so no outbound calls).
- Live Edge test (real CDP): `EDITH_TEST_BROWSER_USE=1 pytest
  tests/test_browser_use_backend.py -k live` (requires browser-use installed; uses
  a local loopback HTTP fixture, with EDITH's URL policy explicitly bypassed for the
  fixture origin only).

## Known limitations / disclosures

- **CDP reconnect wedge (environment)**: browser-use 0.13.10 intermittently drops
  and reconnects its CDP WebSocket in this Windows/Edge environment. EDITH's guard
  keeper re-arms enforcement after any reconnect, but a wedged navigation can block
  the main thread and defeat asyncio timeouts, which made the real-model agent run
  (`validate_combined_live.py --parts agent`) non-reproducible. The deterministic
  enforcement tests above remain green.
- **Dependency pins**: browser-use and headroom both depend on `click`. browser-use
  pins `click==8.3.3`; headroom's range allows newer versions. In a shared venv pip
  resolves to 8.3.3 — expected to be fine but not installed together in this
  report's isolated trial venv (the two trial packages were installed separately).
- browser-use 0.13.10 is a fast-moving CDP API. During this integration one
  breaking detail surfaced: `EnhancedDOMTreeNode.element_hash` is an `int` field on
  live nodes (not a method), which the backend tolerates via a helper. Version the
  extra (`browser-use>=0.13,<0.14`) and re-run the live test after upgrades.
- A stale-target interaction in the browser-use path can leave the tab focused on a
  detached target when Edge reports a media tab; `browser_read` recovers. Treat the
  (logged) `Target ... not found` errors as expected noise.
- `Element.get_attribute` was flaky right after navigation ("Document needs to be
  requested first"); the backend reads attributes from the DOM snapshot and reads
  live text/URLs via `page.evaluate`, so no per-element CDP attribute calls
  remain.
- The live Edge test runs a local loopback server. browser-use's own
  SecurityWatchdog blocks `127.0.0.1` by default; the live test narrows
  `prohibited_domains` for the harness page and allows only the page origin through
  EDITH's policy (constructor is a test-only escape hatch; production
  `AutomationTools` always supplies the secure list and the unrescoped policy).