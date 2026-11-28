# Nexus API Reference

> This document describes the local interface between the frontend (`app/web`) and the Python backend (`app/ui.py`, `app/core`).
> The API is exposed through pywebview's JS API — it is not an HTTP service and only works inside Nexus' own WebView2 window.

中文版：[接口文档](06-接口文档.md)

## 1. Calling convention

Frontend:

```js
const res = await window.pywebview.api.send({ text: 'Hello' });
```

Common rules:

- Every method returns a JSON object; success carries `ok: true`, failure carries `ok: false` and `error`.
- String arguments are UTF-8.
- Long-running calls (sending a message, taking a screenshot) do not block the caller; results are pushed as events.
- Python pushes events by calling:

```js
window.Nexus.onEvent(payload)
```

The frontend already wraps `Nexus.onEvent`; business code never touches `evaluate_js` directly.

## 2. Methods

### 2.1 State and chat

| Method | Arguments | Returns | Notes |
| --- | --- | --- | --- |
| `get_state()` | none | `{ok, version, has_key, mode, assistant_name, output_dir, data_dir, theme, accent, language, profile, hotkey, scenes, settings}` | Startup state, scenes and settings; `profile` contains `avatar` and `avatar_data` |
| `send(payload)` | `{text, attachments?, session_id?}` | `{ok, session_id}` or `{ok:false,error}` | Send a message; image attachments are `{type:'image', data}` (base64), text attachments are `{type:'file', name, text}` |
| `stop()` | none | `{ok}` | Stop the current answer |
| `confirm_reply(payload)` | `{id, allow}` | `{ok}` | Reply to a confirmation request; `id` comes from `confirm_request` |
| `ask_reply(payload)` | `{id, answer?, cancelled?}` | `{ok}` | Reply to a question; `id` comes from `ask_request` |
| `schedule_list()` | none | `{ok, items}` | List scheduled tasks |
| `schedule_delete(payload)` | `{id}` | `{ok}` | Delete a scheduled task |
| `schedule_toggle(payload)` | `{id, enabled}` | `{ok}` | Enable or pause a scheduled task |
| `settings_get()` | none | `settings` object | Read settings |
| `settings_save(patch)` | see §3 | `{ok}` / `{ok:false,error}` | Save settings and broadcast `settings_changed` |
| `test_llm(payload?)` | optional `{base_url, model, api_key}` | `{ok, text}` / `{ok:false,error,hint}` | Send a "connection test" request using the values currently in the form; a passed key is used for this call only and is never stored |
| `pick_folder()` | none | `{ok, path}` | Open the system folder picker |
| `pick_files()` | none | `{ok, paths[]}` / `{ok:false, cancelled?:true}` | Open the system file picker (multi-select) |
| `list_files()` | none | `{ok, items[], output_dir}` | Candidates for `@` references: recently generated files plus the output directory, each with `name/path/size/source` |
| `quit_app()` | none | `{ok}` | Quit the app |

Attachment example:

```js
// Image: data is raw base64 or a data URL
await window.pywebview.api.send({
  text: 'What looks wrong in this screenshot?',
  attachments: [{ type: 'image', data: base64 }],
});

// Text file: the frontend reads the content first; at most 4 attachments, truncated to 32000 characters
await window.pywebview.api.send({
  text: 'Take a look at this log',
  attachments: [{ type: 'file', name: 'app.log', text: '...' }],
});
```

The agent appends text attachments to the end of the user message (`【Attachment name】` plus a code block) and sends images as `image_url`, at most 2 per turn.

Input conventions in the frontend:

- `/` opens the command menu; Enter runs the item (new chat, clear, history, settings, model, screenshot, region, voice, file, stop, help).
- `@` opens file candidates (recent files plus the output directory); Enter inserts `@absolute-path`, and paths with spaces are inserted as `@"..."`. The last item, "Pick a local file…", calls `pick_files`.
- Dropping an image or a text file adds it to the attachment bar; other types prompt the user to use `/file`.

### 2.2 Window and floating orb

| Method | Arguments | Notes |
| --- | --- | --- |
| `win(action, payload?)` | `action`: `hide` / `minimize` / `maximize` / `fullscreen` / `show` / `drag_start` / `drag_move` / `drag_end` | Main-window actions; while dragging, the frontend passes screen coordinates |
| `orb(action)` | `action`: `click` / `show` / `drag_start` / `drag_move` / `drag_end` | Floating-orb actions; `click` opens the main window |

Drag example:

```js
await window.pywebview.api.win('drag_start');
await window.pywebview.api.win('drag_move', { x: 1200, y: 600 });
await window.pywebview.api.win('drag_end');
```

### 2.3 History

| Method | Arguments | Returns | Notes |
| --- | --- | --- | --- |
| `history_list(payload?)` | `{kind: 'sessions'|'files'|'tools', limit?: number}` | `{ok, items}` | Defaults to `sessions`, 40 items |
| `history_get(payload)` | `{id, before_id?, limit?}` | `{ok, session, messages, has_more, oldest_id, total}` | Paged loading: without `before_id` returns the latest page (default 200, max 500); with `before_id` returns an older page. `messages` are in ascending id order; the frontend loops until `has_more=false` and then renders the full history |
| `history_delete(payload)` | `{id}` | `{ok}` | Delete a session and its messages |

### 2.4 Files and screenshots

| Method | Arguments | Returns | Notes |
| --- | --- | --- | --- |
| `open_path(path)` | path string | `{ok}` | Open a file or folder with the default program |
| `reveal_path(path)` | path string | `{ok}` | Select the file in Explorer |
| `workspace_tree(payload?)` | `{session_id?, workspace?}` | `{ok, root, items[]}` | File tree of the current session workspace, falling back to the output directory; nodes are `{type:'dir'|'file', name, path, size?, children?}`, at most 3 levels deep and 280 entries |
| `read_preview(payload)` | `{path, session_id?, workspace?}` | `{ok, kind:'markdown'|'text'|'html'|'image'|'binary', name, path, size, content?, data_url?}` | Preview a file in the session workspace, the output directory, or a recently generated file; text ≤512KB, images ≤12MB; HTML is returned as source and rendered by the frontend iframe |
| `capture_screen(payload?)` | `{mode?: 'region', region?: {left,top,right,bottom}}` | `{ok, base64, data_url, width, height, region?}` / `{ok:false, cancelled?:true, error}` | No arguments means full screen; `mode:'region'` draws a Tk overlay for selection (`GetCursorPos` physical coordinates), independent of the system snipping tool; a `region` may also be passed directly for cropping |
| `voice_toggle()` | none | `{ok, recording}` / `{ok:false, error}` | Local voice input: starts recording if idle, otherwise stops and transcribes; downloads the model in the background if missing |
| `voice_status()` | none | `{ok, ready, downloading, recording}` | Query local voice model and recording state |
| `voice_download()` | none | `{ok, ready?, started?}` | Manually start the SenseVoice model download (hf-mirror, falls back to GitHub) |

Screenshot response example:

```json
{
  "ok": true,
  "base64": "iVBORw0KGgo...",
  "data_url": "data:image/png;base64,iVBORw0KGgo...",
  "width": 1600,
  "height": 900,
  "region": {"left": 100, "top": 100, "right": 300, "bottom": 200}
}
```

Note: screenshots wider than 1600px are scaled down proportionally; PNGs over 4 MB return an error.

## 3. Settings fields

Fields accepted by `settings_save(patch)`:

| Field | Type | Notes |
| --- | --- | --- |
| `base_url` | string | Model endpoint; must be `http(s)://`; default `https://api.deepseek.com` |
| `model` | string | Model name; default `deepseek-flash` |
| `thinking` | string | `auto` (omit the thinking field, let the model decide) / `enabled` (force reasoning) / `disabled` (turn off) |
| `reasoning_effort` | string | `high` / `max` |
| `api_key` | string | Only updated when provided; encrypted with DPAPI on the backend and never returned in plain text |
| `output_dir` | string | Output directory; created if missing, stored as an absolute path |
| `theme` | string | `light` / `dark` / `system` |
| `accent` | string | `blue` / `green` / `violet` / `orange` |
| `language` | string | `zh` / `en` / `system`; the backend resolves `system` to the actual language |
| `profile` | object | `{name, avatar, color}`; `avatar` is orbit/spark/leaf/wave/cube/star, `color` is blue/green/violet/orange/slate; stored on this machine only |
| `hotkey` | string | For example `ctrl+alt+space` |
| `voice_hotkey` | string | For example `ctrl+alt+v` |
| `timeout` | int | Request timeout in seconds, 15–600 |
| `max_tokens` | int | Maximum output tokens; only `65536` (64K) or `131072` (128K); other values are bucketed at the 96K boundary |
| `notify_done` | boolean | Send a tray notification when an answer finishes while the main window is in the background |
| `show_api_errors` | boolean | Whether to show API error details |
| `context_limit` | int | Context tier; only `131072` (128K) or `1048576` (1M); other values are bucketed at the 600K boundary |
| `context_compress` | boolean | Auto-compress: at 50% of the tier the whole session is summarized into one summary |
| `update_repo` | string | GitHub `owner/repo`; leave empty to disable update checks |
| `update_auto_check` | boolean | Whether to check GitHub Releases automatically |
| `autostart` | boolean | Writes to `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` |
| `mode` | string | `safe` / `supervised` / `full`; legacy values `online` / `pro` migrate to `supervised` |
| `assistant_name` | string | Assistant name, up to 24 characters; used in the system prompt and the greeting |
| `profile.avatar` | string | `default` / `custom`; uploads also send `profile.avatar_data` (data URL) |
| `profile.avatar_data` | string | Optional PNG/JPG/WebP data URL, up to 8MB; cropped to a 256×256 PNG when saved |

`settings_get()` / `get_state().settings` return:

```json
{
  "base_url": "https://api.deepseek.com",
  "model": "deepseek-flash",
  "thinking": "auto",
  "reasoning_effort": "high",
  "timeout": 90,
  "max_tokens": 65536,
  "output_dir": "C:\\Users\\<user>\\AppData\\Roaming\\Nexus\\files",
  "theme": "light",
  "accent": "blue",
  "language": "zh",
  "assistant_name": "Nexus",
  "profile": {"name": "", "avatar": "default", "color": "blue"},
  "hotkey": "ctrl+alt+space",
  "voice_hotkey": "ctrl+alt+v",
  "autostart": false,
  "mode": "supervised",
  "notify_done": true,
  "show_api_errors": true,
  "context_limit": 131072,
  "context_compress": true,
  "update_repo": "",
  "update_auto_check": true,
  "last_seen_version": "",
  "onboarded": true
}
```

### 3.1 Onboarding, data and updates

| Method | Arguments | Returns | Notes |
| --- | --- | --- | --- |
| `onboarding_complete(payload)` | same as `settings_save` | `{ok}` | Save onboarding settings, mark onboarding as done, close the window and open the main window |
| `onboarding_skip()` | none | `{ok}` | Skip onboarding and open the main window |
| `show_onboarding()` | none | `{ok}` | Reopen onboarding from Settings |
| `whatsnew_done()` | none | `{ok}` | Close the what's-new page and record the seen version |
| `show_whatsnew()` | none | `{ok}` | Open the what's-new page from Settings |
| `open_data_dir()` | none | `{ok}` / `{ok:false,error}` | Open the data directory in Explorer |
| `clear_history()` | none | `{ok,count}` | Clear all chats, tool records and file records |
| `reset_settings()` | none | `{ok,state}` | Restore default preferences; keeps the API key, profile, language and history |
| `check_update(force)` | boolean | `{ok,has_update,current,latest,notes,page,asset_url,...}` | Check GitHub Releases; returns an error when no repo is configured |
| `update_skip(version)` | string | `{ok}` | Skip the given version |
| `update_install()` | none | `{ok,started}` | Download and install in the background, then exit and restart |
| `open_release_page(url)` | string | `{ok}` | Open the GitHub Release page |
| `context_stats(payload)` | `{session_id}` | `{ok,used,limit,percent,threshold,summary_tokens,messages,summarized}` | Context usage of the current session; summary plus unsummarized messages |
| `compress_context(payload)` | `{session_id}` | `{ok,started}` / `{ok:false,error}` | Compress the whole session in the background; progress is pushed via `context` events; rejected while answering or when no key is configured |
| `perf_stats()` | none | `{ok,platform,full,pid,uptime_s,backend:{cpu_percent,mem_mb,private_mb,threads},app:{cpu_percent,mem_mb,private_mb,processes},system:{cpu_percent,mem_total_mb,mem_used_mb,mem_percent},last_run:{avg_cpu_percent,duration_s,mem_mb}?}` | Live resources of the backend, the whole app and the system; CPU is normalized by logical cores; `last_run` is the average of the latest run |

## 4. Event protocol

Python → frontend, always in this shape:

```json
{"type": "event-name", "...": "fields"}
```

Conversation events carry both `session_id` and the current `run_id` (echoed from the `send` request). The frontend first drops events from other sessions, then drops late streaming, tool, file and end events from a previous run. `changes` keeps its `run_id` so it can be inserted after the current run's answer.

| Event | Fields | Notes |
| --- | --- | --- |
| `state` | `status`: `thinking` / `working` / `idle` / `error` | Current run state |
| `assistant_delta` | `id`, `text` | Streaming text increment |
| `reasoning_delta` | `id`, `text` | Reasoning increment, rendered as a collapsible block |
| `assistant_done` | `id`, `text`, `stopped?`, `network_error?` | A reply has finished; `stopped=true` means the user stopped it or the network dropped; `network_error=true` means the partial answer was kept |
| `tool_start` | `id`, `name`, `args` | A tool starts running |
| `tool_end` | `id`, `name`, `ok`, `summary`, `ms` | A tool finished |
| `confirm_request` | `id`, `title`, `detail`, `command`, `tool` | Ask the user to confirm; the frontend shows a dialog and calls `confirm_reply` |
| `ask_request` | `id`, `question`, `options`, `allow_text` | Ask the user a question; the frontend renders an inline card in the message list (centered, empty state hidden) and calls `ask_reply` with the answer; starting a new chat or clearing the view stops the current run and removes the card |
| `notify` | `title`, `message` | Desktop notification or in-app toast |
| `error` | `message`, `hint?`, `detail?`, `status?` | Error message; `detail` is the raw server error, `status` the HTTP status code |
| `context` | `action`: `usage` / `compressing` / `compressed` / `compress_failed` / `compress_skipped` / `trimmed`; `session_id`, `used`, `limit`, `percent`, `threshold`, `before`, `after`, `manual`, `summarized_count?`, `preview?`, `message?` | Context compression and live usage; the frontend ignores events from other sessions by `session_id` |
| `update_available` | `info`: update check result | A new version was found; the frontend shows the update window |
| `update_progress` | `phase`: `download` / `install`, `done`, `total` | Update download or install progress |
| `update_failed` | `message` | Update failed |
| `history_cleared` | none | All chat history has been cleared |
| `settings_reset` | `state` | Settings were reset; the frontend reapplies state |
| `voice_state` | `recording?`, `downloading?`, `percent?`, `ready?`, `busy?`, `empty?`, `error?` | Local voice state: recording started/stopped, model download progress, transcribing, empty result |
| `voice_partial` | `text` | Temporary live transcription, refreshed about every 1.4 s while recording |
| `voice_level` | `level`, `bands?` | Microphone level 0–1 and 9 band energies, about 12 times per second, used for the waveform animation |
| `voice_result` | `text` | Final local transcription; replaces the temporary text |
| `control_state` | `active`, `released?` | Whether the AI is in Computer Control mode; enabled while desktop tools run. ESC only hands control back and leaves the mode (`released=true`); the run continues and the model receives a `release_control` tool result saying the user took over |
| `todo` | `items`: `[{text,status}]` | Todo list update |
| `files` | `items`: `[{path,name,size}]`, `run_id?` | Generated files or screenshots added to the panel; attached to the current run only |
| `changes` | `items`, `total`, `more`, `added`, `removed`, `run_id?` | Turn change summary; the frontend inserts it after the current run's answer using `run_id` |
| `settings_changed` | `settings` | Broadcast after settings are saved |
| `run_end` | `session_id`, `run_id` | The current turn ended (success, failure or stop) |

Event examples:

```json
{"type":"tool_start","id":"call_ab12","name":"ui_act","args":{"hwnd":123456,"path":"0.2.1","action":"click"}}
{"type":"tool_end","id":"call_ab12","name":"ui_act","ok":true,"summary":"Clicked \"Save\" in \"Notepad\"","ms":180}
{"type":"confirm_request","id":"c9f3a1b2c3","title":"Click \"Save\" in Notepad?","detail":"Target: Save (Button)","command":"0.2.1  click","tool":"ui_act"}
```

## 5. Region picker subprocess protocol

The main process launches a full-screen overlay in a child process so WebView2 is not blocked:

```text
Nexus.exe --pick-region <output-json-path>
```

Child-process behavior:

- Success: writes `{"left":305,"top":228,"right":820,"bottom":560,"width":515,"height":332}`.
- Cancel: writes `{"cancelled": true}`.
- Coordinates are absolute virtual-screen coordinates and may be negative (multi-monitor setups where a screen sits left of or above the primary one).
- The main process reads and immediately deletes the temp file; the child times out after 120 seconds.

Development-mode command:

```text
python app/main.py --pick-region C:\path\to\out.json
```

## 6. Model API

`LLMClient` uses the OpenAI-compatible format:

```text
POST {base_url}/chat/completions
Authorization: Bearer <api_key>
Content-Type: application/json
Accept: text/event-stream
```

Key request fields:

```json
{
  "model": "deepseek-flash",
  "messages": [{"role": "user", "content": "Hello"}],
  "stream": true,
  "temperature": 0.3,
  "max_tokens": 8192,
  "thinking": {"type": "enabled"},
  "reasoning_effort": "high",
  "tools": [{"type": "function", "function": {"name": "...", "description": "...", "parameters": {"type": "object", "properties": {}}}}],
  "tool_choice": "auto"
}
```

`max_tokens` has only two tiers, 65536 (64K) and 131072 (128K), and the selected tier is sent as-is; `reasoning_effort` is only sent while reasoning is enabled.

Weak-network handling: connection errors, timeouts and HTTP 408/500/502/503/504 are retried with exponential backoff of roughly 0.8 s, 1.6 s and 3.2 s, up to 4 attempts; retries are announced through `notify`. If the stream breaks midway, the text received so far is stored as a partial answer with `stopped=true`.

Responses are parsed from SSE `data:` lines; tool-call increments are merged by `index` into `id`, `name` and `arguments`, then normalized to:

```json
{
  "text": "",
  "reasoning": "Reasoning…",
  "tool_calls": [
    {"id": "call_...", "type": "function", "function": {"name": "sys_info", "arguments": "{}"}}
  ],
  "finish_reason": "tool_calls"
}
```

When a tool call happens in thinking mode, the agent puts `reasoning` back into the assistant message as `reasoning_content` and sends it with the next request; otherwise DeepSeek returns 400.

Error mapping:

| HTTP | Message |
| --- | --- |
| 401 | The model key is invalid or expired |
| 404 | Wrong endpoint or model name |
| 429 | Too many requests or insufficient quota |
| 5xx | Retried automatically; if it still fails, the model service is temporarily unavailable |
| Other | Request failed (status code), with the first 500 characters of the response body |

## 7. Web search API

`web_search` / `web_fetch` use the DeepSeek Search / Fetch APIs and share the chat key.

| API | Method and URL | Body |
| --- | --- | --- |
| Search | `POST https://api.deepseek.com/v1/tools/search` | `{"query": "...", "count": 5, "need_content": false}` |
| Fetch | `POST https://api.deepseek.com/v1/tools/fetch` | `{"url": "https://..."}` |

Search returns `results[]`, each with `title`, `url`, `snippet`, `summary`, `content`, `site_name`, `date` and `authority`. Fetch returns `title` and `content` (Markdown).

Nexus-side limits:

- `web_fetch` accepts only http/https and rejects URLs with credentials, localhost, 127.0.0.1, ::1 and *.local.
- Search defaults to `count=5`, at most 10; page content is not returned by default.
- Fetched content is truncated to 12000 characters.
- Billing follows the official price: $0.75 per 1000 successful Search/Fetch requests.

## 8. Local data API

The database is SQLite at `%APPDATA%\Nexus\nexus.db`. Titles, message bodies, tool arguments, file paths, audit details and scheduled tasks are stored as `enc:v1:<base64>` (AES-256-GCM); read APIs return decrypted plain text. The master key is protected by DPAPI and kept in `secret.key`. Settings live in the encrypted file `config.dat`. The schema is documented in `docs/05-项目总文档.md` §5.

`Safety.audit(action, detail, ok)` writes audit rows to the `audit` table; they are never modified through frontend APIs.

## 9. Security notes

- The JS API has no separate authentication; it relies on the "only inside the local WebView2" boundary.
- The frontend never sees the API key in plain text; Settings only submits new values and `settings_get` never returns the key. Settings and history are encrypted at rest.
- `open_path` / `reveal_path` accept paths from the frontend; the frontend only uses file paths found in history.
- `capture_screen` returns the image to the frontend as base64, which uploads it with `send`; this is a known privacy risk described in the README "known risks" section.
- `ask_reply` only accepts the `id` and the text answer from the frontend and cannot be used to trigger tools.
- `schedule_*` only manages the scheduled-task table; execution is done by the Python scheduler thread without frontend confirmation at run time.
- `shell_exec` is not exposed through the JS API; only the model can call it in supervised mode (per-command confirmation) or full-access mode.
