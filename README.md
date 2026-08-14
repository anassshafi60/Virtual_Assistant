# Jarvis

A local desktop assistant for Windows that opens apps, finds your files, and answers you in plain language — all from a hotkey.

![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-blue)

## What it does

Jarvis lives quietly in your system tray. Press one hotkey and a glowing orb appears; type a request in plain language and Jarvis does the rest. It launches applications by name or alias, searches your documents by filename, answers everyday questions, and routes anything it can't handle locally to an optional language model.

Everything runs on your machine — the file index is local SQLite, the orb is a local three.js window, and your API key (if you use one) lives only in your own `config.yaml`.

## Features

- **Launch apps by name** — say "notepad", "open spotify", or "run visual studio" and Jarvis resolves aliases, PATH entries, and Start Menu shortcuts.
- **Instant file search** — finds files across your configured folders in milliseconds via a pre-built index that updates automatically as files change.
- **Open files and folders** — "open budget.xlsx" opens the exact match, or the closest fuzzy match, right where it lives.
- **Hybrid intent routing** — fast regex rules handle the common cases, and an optional LLM classifier picks up everything else, with a graceful fallback when no model is configured.
- **Always within reach** — a system tray icon and global hotkey keep Jarvis one keypress away; starting it twice just summons the orb.
- **Animated orb UI** — a frameless, always-on-top three.js orb animates through idle, listening, thinking, and speaking states.
- **A persona with a pulse** — greets you by the time of day, does arithmetic, tells the date, and keeps its answers short and friendly.
- **Self-updating index** — a background watcher re-indexes files as they're created, changed, or deleted, so search results stay current without manual reindexing.

## How it works

Jarvis is a small pipeline: you say something, it decides what to do, a skill does it, and you hear back.

```text
                    ┌──────────────────────────────┐
                    │   SYSTEM TRAY + GLOBAL HOTKEY │
                    └──────────────┬───────────────┘
                                   │   (summons the orb / console input)
                                   ▼
                        ┌─────────────────────┐
                        │    INPUT (orb / CLI) │
                        └──────────┬──────────┘
                                   │
                                   ▼
                       ┌───────────────────────┐
                       │      INTENT ROUTER     │
                       │  ┌───────────────────┐ │
                       │  │ regex fast path    │ │   "open <app>", "find <term>",
                       │  │ + local answers    │ │   sleep, reindex, math, greetings
                       │  └───────────────────┘ │
                       │  ┌───────────────────┐ │
                       │  │ LLM fallback       │ │   → open_app / search_docs / chat
                       │  └───────────────────┘ │
                       └──────────┬────────────┘
                                  │
                     ┌────────────┴────────────┐
                     ▼                         ▼
          ┌─────────────────┐       ┌──────────────────┐
          │  APP LAUNCHER    │       │  DOC SEARCH       │
          │  aliases / PATH  │       │  SQLite + FTS5    │
          │  / Start Menu    │       │  + live watcher   │
          └────────┬─────────┘       └────────┬─────────┘
                   │                          │
                   └──────────┬───────────────┘
                              ▼
                    ┌─────────────────────┐
                    │   RESPONSE (orb/CLI) │
                    └─────────────────────┘
```

The tray and hotkey are the outer shell: they run regardless of whether the orb is open, and closing the orb never stops the assistant.

## Tech stack

| Component | Choice | Why |
| --------- | ------ | --- |
| Language | Python 3.11+ | Fast to iterate on, easy to read, strong stdlib for the small I/O tasks |
| CLI & arg parsing | argparse (stdlib) | Zero-dependency entry point |
| Config | PyYAML | Human-editable, git-friendly config file |
| File index | sqlite3 + FTS5 | Single-file, no server, instant ranked search |
| Live indexing | watchdog | Reacts to file changes so search stays fresh |
| App launching | os.startfile + shutil.which | Native Windows behavior, no shell parsing |
| Orb UI | pywebview + three.js | Real 3D animation in a dependency-light frameless window |
| Tray icon | pystray + Pillow | Simple, cross-thread-safe tray menu |
| Global hotkey | keyboard | System-wide key capture with one call |
| LLM fallback | requests + any OpenAI-compatible API | Bring your own model (OpenRouter, OpenAI, etc.) |

## Getting started

```bat
:: 1. Clone the repository
git clone https://github.com/your-user/jarvis.git
cd jarvis

:: 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate

:: 3. Install dependencies
pip install -r requirements.txt

:: 4. Create your config from the template (config.yaml is git-ignored)
copy config.example.yaml config.yaml
::    then open config.yaml and replace the placeholder API key

:: 5. Try it in the console
python main.py
::    (type "reindex" once to build the file index, then "find budget")

:: 6. Run it as a tray app with the global hotkey
python main.py --background
::    (or choose "Reindex Documents" from the tray icon to build the index)
```

That's it — after step 5 you can type `reindex`, then `open notepad` and `find budget` and hit Enter. After step 6, press `Shift+Space` to summon the orb. The file index is only built on demand (`reindex`) or as the background watcher sees file changes, so a first-time run needs one `reindex` before `find` returns results.

## Usage

| You say | What happens |
| ------- | ------------ |
| `open notepad` | Launches Notepad (also works as just `notepad`) |
| `find budget spreadsheet` | Searches the index and lists matching files with their paths |
| `open budget.xlsx` | Opens the exact — or best fuzzy — file match directly |
| `reindex` | Rebuilds the file index from the configured folders |
| `what time is it` | Answers locally, no internet needed |
| `2 + 5 * 3` | Evaluates the arithmetic and replies with the result |
| `hello` / `who are you` | Small talk through the built-in persona |
| `go sleep` | Closes the orb and exits the assistant |

## Configuration

Everything lives in `config.yaml` (copy `config.example.yaml` to create it):

| Field | Meaning |
| ----- | ------- |
| `app_aliases` | Keyword → executable map for fast app launching. Merged over Jarvis's built-in aliases (`notepad`, `calc`, `cmd`, `settings`, …). |
| `index_folders` | Folders recursively indexed for search. `~` expands to your home; `~/This PC` expands to every fixed drive. |
| `llm` | Optional OpenAI-compatible endpoint. `provider` can be `openrouter` / `openai` / `custom`; `base_url` is auto-derived from `provider` when empty. Leave `api_key` blank to run entirely offline. |
| `hotkey` | Global hotkey that summons the orb (keyboard-library format, e.g. `shift+space`). |

## Project structure

```text
jarvis/
├── main.py                     # entry point: console loop or --background tray mode
├── jarvis_launcher.py          # windowed launcher for the PyInstaller build
├── build_exe.py                # builds dist/Jarvis.exe (PyInstaller)
├── create_shortcut.py          # creates a desktop Jarvis.lnk shortcut
├── start_jarvis.bat            # one-click background start (prefers pythonw)
├── requirements.txt            # pinned, grouped dependencies
├── config.example.yaml         # checked-in config template (no secrets)
├── config.yaml                 # your local config (git-ignored)
├── jarvis/
│   ├── router.py               # intent routing: regex fast path → LLM fallback
│   ├── core/
│   │   ├── config_loader.py    # config.yaml parsing into typed Config
│   │   ├── logger.py           # single file logger for the whole app
│   │   ├── paths.py            # resolves app root for logs/data (exe-aware)
│   │   ├── tray.py             # system tray icon + menu
│   │   ├── hotkey.py           # global hotkey + orb summon (tk fallback kept)
│   │   └── single_instance.py  # one-instance mutex + "show" listener
│   ├── skills/
│   │   ├── app_launcher.py     # open apps by alias / PATH / Start Menu
│   │   ├── doc_search.py       # SQLite + FTS5 index, search, open, reindex
│   │   └── index_watcher.py    # watchdog observer keeping the index fresh
│   └── ui/
│       ├── orb_window.py       # pywebview bridge (OrbAPI) + window setup
│       └── assets/
│           ├── orb.html        # the three.js particle orb + command overlay
│           └── vendor/         # local three.js + addons (no CDN at runtime)
├── assets/
│   ├── icon.ico                # app icon
│   └── make_icon.py            # regenerates icon.ico
└── data/
    └── file_index.db           # search index (git-ignored, rebuilt on demand)
```

## Roadmap

Planned — not yet built:

- **Voice input** — trigger the orb by voice and let it speak replies, so hands-free use is possible.
- **Multi-command chains** — support phrases like "open notepad and search for notes" in a single request.
- **Per-file actions** — right-click-style actions on search results, such as "copy path", "show in folder", or "send to email".

## License

[MIT](./LICENSE) © Jarvis contributors.

<!-- screenshot: orb popup in glass-panel state, showing a typed command and Jarvis's reply above the input -->
