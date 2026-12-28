<p align="center">
  <img src="icons/goblinaddon.png" width="96" alt="GoblinAddon icon">
</p>

<h1 align="center">GoblinAddon</h1>

<p align="center">
  One window for your own World of Warcraft addons – build them with AI or code them yourself,<br>
  keep them up to date with every patch and release them to CurseForge.
</p>

<p align="center">
  <a href="../../releases/latest"><b>Download</b></a> ·
  Windows · macOS (Apple silicon) · Linux
</p>

![GoblinAddon overview](.github/screenshots/overview.png)

## Features

**Create with AI**
- Chat with an AI right inside each addon's folder: Claude, ChatGPT (Codex) or Gemini – pick model and effort per chat.
- The AI follows the addon's own rules (`AGENTS.md` / `CLAUDE.md`) and can never commit, tag or push. Every change waits for you.
- Paste a screenshot straight into the chat with Ctrl+V – the AI sees the picture.
- See how full the chat is: a meter by the input shows the context (for Claude, where it starts summarising), the tokens used and how much of your AI plan's quota is left. *New chat* sits next to it and lights up when it is time for one (the level is yours to set), and `/clear` starts a new conversation with any AI.
- Skills: short WoW guides the AI reads only when a task fits – fixing a Lua error, updating for a patch, the rules addon code must follow (combat lockdown, taint, SavedVariables …). Fewer wrong guesses, less reading. Add your own in *Settings* (the same name replaces one of GoblinAddon's); they work with every AI and survive updates.

**Lua errors from the game**
- Errors from BugSack – or from the optional GoblinAddon helper addon if you don't use BugSack (*Settings*, nothing is installed unless you choose) – show up on the addon they belong to and go straight to the chat: "find the cause and fix it". *Fixed* clears them without asking the AI.
- The helper has its own error window in the game: it opens when an error happens (after loading screens and combat), the text can be copied, and *Reload* sends it to GoblinAddon. It also catches Lua warnings, and `/galog errors` opens the list. Its minimap button turns red and shows the number of errors this session (click = the error window, `/galog minimap` hides it).
- A debug log for your addons: `if GoblinAddon_Log then GoblinAddon_Log("hp", hp) end` shows up on the addon's page after /reload (`/galog` in the game).
- Errors in other people's addons are listed too, with a ready report (addon, version, WoW version, stack, locals) to copy and send to their developer.
- The AI checks WoW's API on your computer before it uses a function, event or frame type – no guessing from what it learned before the patch, no web searches (see *The WoW API, built in*).

**Code yourself**
- Built-in editor (Monaco, the editor from VS Code) with WoW API completion, hover and Ctrl+click to your own functions.
- Errors on the lines as you type: bundled luacheck plus calls to API functions that no longer exist in the game.
- Several files open in tabs, each with its unsaved text, undo and cursor. Go to a file with Ctrl+P, to a function with Ctrl+Shift+O (in the file) or Ctrl+T (in the whole addon).
- *Where is it used?* (Shift+F12) and *Rename* (F2) read the Lua code, not just the text: a local stays in its scope, `ns.Foo` is followed between files, and you see every change before it is made. What cannot be told for certain is listed, never guessed.
- The Files tab shows what the toc and XML load, what is missing and what is never loaded. Search and replace across all files, or open in your favourite editor.

**The WoW API, built in**
- GoblinAddon keeps its own copy of World of Warcraft's API on your computer, built from two public sources: [Ketho/BlizzardInterfaceResources](https://github.com/Ketho/BlizzardInterfaceResources) (every function, frame type, widget method and event in the game) and [Gethe/wow-ui-source](https://github.com/Gethe/wow-ui-source) (Blizzard's own UI code and API documentation: arguments, return values, event payloads, old names that still work for a while).
- It is downloaded on first use and refreshed after each patch (nothing is bundled, so it is never out of date with the game).
- The editor uses it for completion (`C_Item.`, `frame:`, events in `RegisterEvent("…")`, frame types in `CreateFrame("…")`), hover documentation and parameter help.
- It marks calls that would fail in the game: functions and frame types that don't exist, old names, and plain functions that moved into a `C_` namespace.
- On patch day it is compared with the previous patch to find exactly what was removed – and which of your addons use it.
- **The AI uses it too.** Every AI (Claude, ChatGPT and Gemini) is told to look up WoW functions, events, frame types and methods in this copy before using them, instead of guessing or searching the web. It asks GoblinAddon directly (`goblinaddon --api C_Container.GetContainerItemInfo BAG_UPDATE`, or `--search Container` when it doesn't know the exact name) and gets a few lines back: the signature and return values, an event's payload, which frame types have a method, or "deprecated – use C_X.Y" for an old name. That is a few hundred tokens instead of whole web pages, so it uses less of your AI plan, and the answer matches the patch you actually play. The lookup only reads, and GoblinAddon allows it for every AI, so it never stops to ask for permission.

**Patch day**
- Notices a new game build and checks every addon against the new API: removed functions, old names, and plain functions that are now namespaced.
- An AI report on what changed and how it affects your addons, and the toc Interface number bumped in one click.

**Release**
- Push and Release show exactly what will happen before anything runs: version bump, changelog entry (with an AI draft), commit, tag and push.
- *Pull* takes down what is on GitHub but not on your computer. You see the commits, files and diff first; your own changes are kept, and it stops if both sides changed the same lines.
- No changelog file? What you write in Release goes into the release commit, and the workflow puts it on CurseForge. Commits that are nothing for the players (e.g. only lint comments) can be marked *No release needed* – the warning goes quiet until the next commit.
- A tag starts the addon's own release workflow and uploads to CurseForge. A built-in guide sets that up once: you add the CurseForge API token yourself as a secret on GitHub (the guide opens the right page), enter the project ID, and GoblinAddon adds the workflow.
- Keys stay out: Push and Save version stop if a file would commit something that looks like a key or password (GitHub, OpenAI, Anthropic or Google tokens, private keys, lines like `api_key = "…"`, `.env` files …) – the key itself is never shown.
- New addon: folder, toc, Lua, short AI rules (`AGENTS.md`) with the details in `docs/notes.md`, git and a private GitHub repo in one step. Import your existing addons from GitHub.
- Back to an older version from *Commits*: the files become as they were, nothing is rewritten – you save it like any change.
- Remove an addon from the list (right-click) – and, if you choose, its folder and history. Also shown before anything is done; your GitHub repo is never touched.

**Everywhere**
- The same app on Windows, macOS and Linux, in English or Swedish, with class colours as accent.
- Updates itself: see what's new and update from inside the app.

| | |
|---|---|
| ![Editor](.github/screenshots/editor.png) | ![New addon](.github/screenshots/newaddon.png) |
| **Code yourself** – the editor with WoW API help and errors on the lines | **New addon** – everything is shown before it is done |

## Install

Download the zip for your system from the [latest release](../../releases/latest) – the release page has step-by-step instructions for each system.

- **Windows:** unzip and start `GoblinAddon.exe`.
- **macOS** (Apple silicon, M1 and later – Intel Macs are not supported): unzip and drag `GoblinAddon.app` to Applications. The app isn't signed by Apple, so the first time use *System Settings → Privacy & Security → Open Anyway*.
- **Linux:** `tar xzf GoblinAddon-linux.tar.gz` and start `GoblinAddon/GoblinAddon`.

On first start a short guide asks for your WoW folder and work folder, and checks that `git`, `gh` (GitHub CLI) and an AI CLI (`claude`, `codex` or `gemini`) are signed in.

## Connect your AI account

GoblinAddon doesn't have an AI of its own. It runs the official command-line tool of the AI you choose, signed in with **your own account** (a subscription or API key you already have). You need at least one of them. Without one, *Code yourself* still works fully.

| AI | Tool to install | Sign in |
|---|---|---|
| Claude | [Claude Code](https://docs.claude.com/en/docs/claude-code/setup) | `claude auth login` |
| ChatGPT | [Codex CLI](https://developers.openai.com/codex/cli) | `codex login` |
| Gemini | [Antigravity CLI](https://antigravity.google/docs/cli/) | `agy login` |

1. Install the tool for your AI (links above).
2. Start GoblinAddon. The first-start guide (you can open it again from *Settings*) shows which tools are found and offers a **Sign in** button that opens a terminal with the command above.
3. Sign in in the browser window that opens, and come back. The guide checks until it sees you're signed in.
4. Choose the AI, model and effort above the chat. You can switch at any time.

## GitHub – or only on your computer

GoblinAddon always keeps a version history of your addons with **git** ([download](https://git-scm.com/downloads) – already installed on most Macs and Linux). GitHub is optional. The guide asks which one you want, and you can change your mind later.

**With GitHub** each addon gets its own **private** repository: a backup in the cloud, and what CurseForge uploads need.

1. Install [GitHub CLI](https://cli.github.com) (`gh`) and create a free [GitHub account](https://github.com/signup) if you don't have one.
2. In the guide, choose **Use GitHub** and press **Sign in**. A terminal opens with `gh auth login`:
   - *Where do you use GitHub?* → **GitHub.com**
   - *Preferred protocol?* → **HTTPS**
   - *Authenticate Git with your GitHub credentials?* → **Yes**
   - *How would you like to authenticate?* → **Login with a web browser**. Copy the one-time code, press Enter and paste the code in the browser.
3. Back in GoblinAddon the guide sees that you're signed in. Now **Push** sends your changes to GitHub, **Release** tags a version for CurseForge, **New addon** creates the private repo, and **Import** fetches the addons you already have on GitHub.

**Only on your computer** – choose **Skip – only on this computer** in the guide. Nothing goes to GitHub:
- The button **Push** becomes **Save version**: your changes are saved as a version with git on your computer, and you see every version under *Commits*.
- New addons are created with git only, without a repository on GitHub.
- Release to CurseForge and Import from GitHub need GitHub. Everything else works the same: the AI chat, the editor, the patch check and the toc update.
- Remember to back up your work folder yourself, since there is no copy in the cloud.

You can connect GitHub later from *Settings*. The choice applies to new addons. Existing addons keep what they have.

## Privacy

**Nothing is sent to the developer of GoblinAddon.** There is no account, no telemetry, no analytics and no server of ours.

- Your addons, chats, settings and logins stay on your own computer.
- When you chat, your messages and the addon's files go **directly from your computer to the AI you chose**, through its own tool and under your own account and that provider's terms. That's the only AI traffic there is, and only when you use it.
- Push and Release go to **your own** GitHub repositories with your own `gh` login.
- GoblinAddon never sees your CurseForge API token. You paste it yourself on GitHub as an encrypted [Actions secret](https://docs.github.com/actions/security-for-github-actions/security-guides/using-secrets-in-github-actions) (`CF_API_KEY`); GoblinAddon only checks that the name is there (`gh secret list` shows names, never values). GitHub never shows the token again – not even to you – and only workflows in that repository can use it.
- The only other things GoblinAddon downloads are public files: the WoW API lists from GitHub ([Ketho/BlizzardInterfaceResources](https://github.com/Ketho/BlizzardInterfaceResources), [Gethe/wow-ui-source](https://github.com/Gethe/wow-ui-source)) and the check for a new version of GoblinAddon on GitHub's releases page.

### From source

```sh
pip install -r requirements.txt   # PySide6, lupa
./goblinaddon.py
```

Tests: `pip install pytest && python3 -m pytest tests/`

## How it works

GoblinAddon changes your addons only through git and its own plans: every action is worked out first, shown to you, and then done exactly as shown. Your files, settings and AI logins stay on your own computer.

Built with Python 3 and PySide6/QML. Bundled: [luacheck](https://github.com/lunarmodules/luacheck) and [argparse](https://github.com/mpeterv/argparse) (MIT), [Monaco Editor](https://github.com/microsoft/monaco-editor) (MIT), the fonts [IBM Plex](https://github.com/IBM/plex) and [Chakra Petch](https://github.com/m4rc1e/Chakra-Petch) (SIL Open Font License).

## Report a problem

**Settings → Report a problem** opens a [bug report](https://github.com/Kaytho-git/goblinaddon/issues/new?template=bug_report.yml) on GitHub with your GoblinAddon version and system filled in – nothing else is sent. Ideas and wishes are welcome too: [Issues](https://github.com/Kaytho-git/goblinaddon/issues/new/choose).

## License

[MIT](LICENSE). The bundled luacheck, argparse and Monaco Editor (MIT) and fonts (SIL Open Font License) keep their own licenses, included next to them.

GoblinAddon is not affiliated with or endorsed by Blizzard Entertainment. World of Warcraft is a trademark of Blizzard Entertainment, Inc.

