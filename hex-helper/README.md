# Hex Helper 0.3

A small Linux companion for [Hex](https://anoma.ly/hex/linux), maintained inside the Jarvis repository. Use it as an application, a headless transcription engine, or a read-only MCP server. It does not change the Jarvis assistant, Hex settings, your desktop shortcuts, or OpenCode configuration.

**Create** turns selected text into an editable brief, report and slide deck. Try it without a microphone or account by choosing **Create → Try example → Offline → Generate draft**. Open **Slides** to present or **Save** for PowerPoint and Word.

## Install on Pop!_OS

Use the download command in the [installation guide](INSTALL.md) or run `bash hex-helper/install.sh` from a checkout. The installer targets your user account, adds a **Hex Helper** launcher and starts the window if a graphical session is available. Set `HEX_HELPER_NO_LAUNCH=1` for unattended installs. No root privileges, pip environment or Node runtime are required. Before upgrading, save the current recording and choose **Engine status → Quit engine**. If an older engine is still running, the installer leaves it active and prints a reminder to restart it.

Requirements

- Linux and Python 3.10+ with SQLite. Speech transcription needs the [Hex application](https://anoma.ly/hex/linux) with an installed speech model. Run Hex once and choose a model that supports your language. You can use the document editor directly with text files.
- PipeWire with PulseAudio compatibility and `pactl` / `parec` (Ubuntu package `pulseaudio-utils`), or native `pw-dump` / `pw-record` (package `pipewire-bin`). The native fallback lists Audio/Source nodes. If no default is available, choose the input explicitly.
- Brave, Chrome or Chromium for an app-style window. The fallback opens your default browser. Set `HEX_HELPER_BROWSER=default` to force that path. The UI assets are local. File selection uses Zenity or KDialog when available and includes a built-in folder browser.
- If the launcher is outside your shell PATH, use `"$HOME/.local/bin/hex-helper"` in place of `hex-helper`.

## Record and monitor

1. Open Hex Helper, name the session, choose an input and set the destination. A new folder is created on first save. You can type an absolute path or a path beginning with `~/`. The default is `~/Hex-Notlar`. Switch between English and Turkish with the globe button.
2. Choose plain text, Markdown or SRT and press **Start recording**. Use **Focus** for larger captions, the downward arrow to enable or disable auto-scroll, and the flag to mark a moment. The flag uses the latest visible speech as a label. A bookmark time is relative to captured audio. It can precede a delayed transcription in arrival order. Pause releases the microphone. Resume starts a fresh stream in the same journal, excluding the gap.
3. Switch applications freely. Only the explicit copy button writes to the clipboard. The waveform shows recent microphone peak levels during recording. While idle it is decorative. Provisional text may change. Final segments append to disk immediately. Press **Stop & save** to drain pending audio. If all windows disconnect for about 15 seconds, a GUI-started mic session stops automatically. Minimize to keep working.
4. Use **History** to find notes by title or content. **Export** creates a fresh TXT, Markdown, SRT or JSON copy. No existing note is overwritten. SRT stores speech cues only. Marks remain in the journal and other exports. For existing audio/video, choose **Transcribe file**. Hex CLI returns continuous text without segment times, so file imports do not support SRT.

Automatic mode uses the [Hex local streaming API](https://github.com/anomalyco/hex/blob/dev/docs/streams.md) with the model and language already loaded in Hex. Models without partials show finalized segments at pauses. Select a specific speech language or installed model ID to use the [CLI](https://github.com/anomalyco/hex/blob/dev/docs/cli.md) instead. CLI fallback continuously captures while processing short clips, usually 3–8 seconds plus inference time. Words crossing a hard clip boundary can be less accurate. No automatic model downloads. If a running stream fails, the session reports the error and retains finalized entries. Unfinalized audio can be lost. An input queue of 120 seconds bounds the backlog. Keep the computer awake for continuous recording.

## Floating captions and recent audio

Press **Captions** to show recent speech and the latest draft in a separate window. This uses [Document Picture-in-Picture](https://developer.chrome.com/docs/web-platform/document-picture-in-picture) where available. If your browser opens a regular pop-up, you can pin it using your window manager if supported. Keep the main window open. The caption window follows the selected note. Use **A−** and **A+** for text size, **◐** for dimmer controls, or the flag, pause and stop buttons to control a live recording. A low-input message appears after seven seconds below the signal threshold.

| Shortcut in the app | Action |
| --- | --- |
| Alt+C | Open or close captions |
| Alt+P | Pause or resume |
| Alt+M | Add a bookmark |
| Alt+R | Open the last moments of a live recording |
| Alt+G | Toggle focus mode |
| Alt+S | Stop and save the active recording |

These shortcuts are inactive while editing a field or using a dialog. Open **Shortcuts** for commands you can bind in COSMIC to work across applications. The installer leaves all desktop shortcuts untouched.

**Last moments** lets you preview, copy or save the last 30, 60, 120 or 300 seconds as a separate TXT file. The preview uses the time when you opened the dialog. It includes whole finalized segments that overlap the interval, so a sentence may start before the cutoff. Open the dialog again to include newer lines. You can also use this feature on a completed microphone session.

For audio, choose **Audio buffer** before recording. It is off by default and resets after each start. The buffer keeps the last 30, 60, 120 or 300 seconds of captured 16 kHz mono sound in memory. Pause gaps do not count. Use **Save WAV** while recording or paused. The WAV ends at the click and includes only the sound available then. Both WAV and TXT copies go next to the original transcript. When the session ends, the engine releases the buffer. A finished transcript cannot recover unsaved audio.

## Create a brief, report or presentation

1. Open a session. Click **Create** in the header or **Brief, report and slides** under Assistant. Only the currently visible finalized lines are copied into the studio. If you have filtered the transcript, clear the filter to include everything. **Use visible lines** refreshes this snapshot. **Add session** searches your journal and appends a different note. **Open** accepts UTF-8 TXT, Markdown and Hex Helper draft JSON.
2. Review and edit the source. **Mask sensitive details** replaces common email, telephone and key patterns in the title, source and instructions. It may miss private information or replace measurement numbers. Inspect the result. The original transcript remains unchanged. The studio accepts 90,000 characters and 3,200 passages per request.
3. Choose a connection below. With a model, select a writing style, output language, section target and audience. Choose **Research and lab** for methods, units and uncertainties, **Lesson and study notes** for examples and questions, **Decisions and tasks** for follow-ups, or **Engineering and OpenCode** for implementation tasks. Offline mode uses original sentences and leaves model-only controls disabled.
4. **Generate draft** uses one shared result for all outputs. Before model generation, review the destination and request count. Long sources are summarized in groups of about 9,600 characters followed by one synthesis request. Context limits, charges and language quality depend on your model. Stop generation to prevent later requests. A request already delivered may still run. Closing the studio panel leaves generation running in the application.
5. In **Report**, expand a source number to check the original passage. A valid number does not verify a claim. Use the pencil to change headings, body text, slide bullets, speaker notes, references and tasks or reorder sections. In **Slides**, use the on-screen arrows or keyboard left and right while the viewer is focused. **Full screen** hides the notes.
6. Use **Save** to choose a destination. Each save creates an independent file. Reopen a JSON draft to continue editing after restarting. Unsaved drafts are held in the app window.

| Output | Contents |
| --- | --- |
| PowerPoint PPTX | Editable widescreen slides, light or dark theme, speaker notes and action items. Up to four points fit on each page. Long slide text may be shortened visually. Full paragraphs and points stay in the notes. |
| Word DOCX | Report with headings, paragraphs, action list and optional cited excerpts |
| HTML | Standalone printable report. Open in a browser to print or save as PDF |
| Markdown and TXT | Markdown report for note apps and a plain-text brief |
| OpenCode MD | A task brief to review before using in a code project. No command execution |
| JSON draft | Editable document including **all** source passages. Keep this file private |

### Connect a model

The studio has a separate connection selector. Changing it does not change the microphone engine, local live assistant or MCP permissions. There is no automatic cloud fallback. You can list models where the provider offers a catalog, or enter an exact text model ID. Check model access, project billing and quota with your provider. Cloud requests can cost money. No actual provider account or subscription is included.

| Option | How to connect |
| --- | --- |
| Offline | No model or network. Selects sentences for an initial outline. It cannot translate or synthesize new conclusions. |
| Jan, Ollama, LM Studio, custom | Start an OpenAI-compatible local API. Default ports are 1337, 11434 and 1234 respectively. Enter a key if required. Discover or enter the model ID. Check whether a local server relays data. |
| Start here | Use an installed `ollama` with local models or `llama-server` with a trusted GGUF file. Hex Helper starts its own process on a loopback port and requests local-only Ollama mode. Allow time for loading, then list models. With GGUF, use the preset alias `hex-helper`. Stop this process from the same panel or quit the engine. Existing servers stay untouched. |
| ChatGPT | Choose **Continue with ChatGPT**, sign in and grant eligible plan usage. The open-source OAuth flow uses a separate host ID, PKCE, verified ID tokens and the Responses API. Install the system package `python3-cryptography` if needed. Review [usage](https://chatgpt.com/settings/usage). You may also select OpenAI API key billing separately. |
| Google Cloud | Install [gcloud](https://cloud.google.com/sdk/docs/install), choose Google Cloud OAuth, connect in the browser, enter the billing-enabled project ID and type a Gemini model ID supported in the global Vertex AI region. Enable the Vertex AI API and grant your account inference access. Google Gemini API key mode uses the Gemini Developer API separately. |
| Claude Console | Install the [Anthropic CLI](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/authentication) named `ant`. Connect and approve your Console workspace in the browser. The workspace pays for requests. You can also use an Anthropic developer key. |
| DeepSeek | Use a [DeepSeek API key](https://api-docs.deepseek.com/) for the direct connection. For OAuth choose OpenRouter, then select an available `deepseek/…` model. |
| OpenRouter | [OpenRouter OAuth](https://openrouter.ai/docs/guides/overview/auth/oauth) uses PKCE and returns a user-controlled key. Its approval page lets you set limits. You can also paste an existing key. OpenRouter and its downstream provider receive your request. Manage billing and revoke keys at [OpenRouter](https://openrouter.ai/keys). |

Manual studio keys are cleared when switching providers or closing the panel. Google and Claude use their official CLI commands with per-app configuration directories. Their login, credential and logout operations are separate from your normal CLI profiles. Install the CLIs in your desktop PATH. CLI login requires a graphical desktop session. If a browser does not open, check the installed executable and the provider instructions.

Account credentials are stored locally under the app data directory in `connections/`. The directory is private on POSIX filesystems. The ChatGPT and OpenRouter credential file uses mode 0600 and is **not encrypted**. Never share this directory. ChatGPT sign-out attempts token revocation, then removes the tokens while retaining the account registration and host ID. OpenRouter disconnect removes the local key. Revoke the grant at the provider if needed. See [ChatGPT sign-in](https://developers.openai.com/siwc/token-sharing-open-source/sign-in) and [account management](https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions).

### Generate from the terminal

The following examples export several formats from one generation. Replace `SESSION_ID` and `MODEL_ID` with your own values. You can also pipe text into `--input -`.

```sh
hex-helper compose --input notes.txt --format report --format slides --format draft
hex-helper compose --id SESSION_ID --provider local --port 1337 --model MODEL_ID --lang tr --mode research --format slides --format report --evidence
hex-helper connections
hex-helper compose --input notes.md --provider chatgpt --profile PROFILE_ID --model MODEL_ID --allow-cloud --format report
```

For OAuth, connect in the studio first. Use `connections` to see ChatGPT profile IDs. Use `--project` for Google Cloud. For manual API keys use the environment variable `HEX_HELPER_MODEL_KEY` in the invoking process. Never put secrets in command arguments. External generation requires `--allow-cloud`. Use `--mask` for pattern replacement. Review the source file first. The CLI writes to the selected folder, the recording's directory for a journal ID, or the current directory for text inputs. Run `hex-helper compose --help` for all options.

## Local assistant and history search

Open **Assistant**, choose Jan, Ollama, LM Studio or a custom local port and start your OpenAI-compatible server. Supply a key if required. Refresh the model list or enter an installed model ID. Hex Helper keeps the key in this window. Check whether your server relays data to a cloud provider.

- **Send to model** sends the selected transcript, recent lines or bookmarked passages for a summary, action list, cleanup, translation or answer. Above 60,000 characters, select a smaller scope. Your model's own context size also applies.
- **Live assistant** offers incremental translation or an updated summary in Turkish, English, German, French or Spanish. Confirm the model and port during a mic session. Only newly finalized speech is sent. The summary also sends the previous notes on each update, usually at intervals of at least 18 seconds. The translation appears in the caption window. Delays depend on speech segmentation, window scheduling and inference speed. Save the output separately as Markdown using the download button before switching sessions or starting another live task. Closing the window, changing notes or stopping live assistance prevents future requests. A server may finish a request it has already received.
- **Ask history** can search by word across the local journal without a model. Select the timestamp or session name to jump to the original line. To ask a chat model, select one to six excerpts and confirm the request. The model receives the question, selected text, titles and available timestamps. Compare its citations with the originals.
- **Semantic search** is optional. For each completed note, enter an embedding model ID under **Assistant → Semantic search** and confirm **Index this session**. This sends that note in chunks to the local `/v1/embeddings` endpoint. The journal stores normalized vectors for up to 3,000 chunks per note. In **Ask history**, select semantic search and use the same port and embedding model. This sends the search phrase to that model. **Remove from index** deletes the session's vectors and keeps the text. Indexing and MCP sharing are separate choices.

## Engine and shortcuts

The following commands share one user-owned process. Only one recording or import can run at a time.

```sh
hex-helper doctor
hex-helper engine                      # foreground server, idle until explicitly started
# In another terminal, or without the above command to auto-start a background server
hex-helper start --title "Lab notes" --folder "$HOME/Hex-Notlar" --format md --buffer 60
hex-helper watch --text                # Ctrl+C stops the viewer only
hex-helper mark "Follow up on the calibration"
hex-helper excerpt 30 --save           # recent finalized text and a new TXT file
hex-helper clip 30                     # save a WAV from the enabled buffer
hex-helper pause
hex-helper resume
hex-helper stop
hex-helper status                      # wait for done or error before the next start
hex-helper list "calibration"
hex-helper start --file "$HOME/Downloads/talk.wav" --format txt
hex-helper gui
hex-helper shutdown                    # finalize active work and close the engine
```

`hex-helper toggle` starts or stops a background mic session. To assign it in COSMIC, create a custom shortcut using the absolute path to the executable followed by `toggle`. Avoid the existing Hex dictation shortcut. A session started by CLI continues after all windows close. Check `hex-helper status` and explicitly run `hex-helper stop` when done.

For automation, `watch` emits JSON lines with status, drafts and finalized entries. Use `read ID --after SEQ` to resume from a stored sequence. Poll `status` for completion. Commands return the accepted action, not an assurance of successful input. `devices`, `list` and `read` need a running engine. It binds a random IPv4 loopback port. Its owner-only discovery file is `$XDG_RUNTIME_DIR/hex-helper-run/engine.json`, with the data directory as fallback. Treat its bearer token as private. Local clients can POST JSON objects to `/api/status`, `/api/start`, `/api/read`, `/api/mark`, `/api/pause`, `/api/resume` and `/api/stop` with that bearer token. Example request bodies are `{"settings":{"title":"Trial","fmt":"txt"}}`, `{"id":"…","after":0}` and `{"label":"Important"}`. Use the CLI or MCP for third-party integrations.

## OpenCode and other MCP clients

MCP mode uses stdio with the classic initialize handshake through revision 2025-11-25. It operates independently of the desktop process. Open **OpenCode & MCP** in the UI for absolute-path configuration snippets. Alternatively, print a fragment and merge it into the existing configuration, preserving other servers.

```sh
hex-helper opencode           # OpenCode v2, mcp.servers with protocol legacy
hex-helper opencode --v1      # OpenCode v1, mcp with enabled
opencode mcp list
```

Other clients can run the installed binary with the single argument `mcp`. Restart the client after configuration. First use a test session. Choose **Share with MCP** on that session and ask the model to list shared sessions, read the selected ID, and summarize the most recent entries. Disable sharing to revoke future requests. The server exposes four read-only tools.

| Tool | Input |
| --- | --- |
| list_sessions | Optional offset and limit |
| read_session | id, optional after and limit. Pass next_after to receive later entries |
| search_sessions | query, optional offset and limit |
| list_bookmarks | id, optional after and limit |

All offsets and time fields in speech entries are milliseconds except the sequence number. Limits are 1–100. The tools do not start a microphone, invoke a model, modify records, or read arbitrary paths. They see only sessions explicitly shared, including future finalized entries in those sessions. This is a restriction on the MCP interface. Other software running as the same OS user may have its own filesystem or shell privileges.

## Privacy and maintenance

- Obtain the necessary permission before recording other people. Check the selected input. Hardware or virtual inputs may carry other audio. This helper does not request the system output monitors.
- The journal and settings live in `$XDG_DATA_HOME/jarvis/hex-helper`, by default `~/.local/share/jarvis/hex-helper`. Plaintext is stored with user-only permissions on filesystems that honor POSIX modes. Files exported to synced folders may be uploaded by other software. **Remove from history** drops the journal entry and MCP visibility, leaving independent files in place. It is not secure erasure.
- Persistent audio clips require an enabled buffer and an explicit save. The optional buffer uses ordinary process memory and may be subject to OS swap. CLI transcription uses temporary WAV files under `/dev/shm`, removed on normal completion. Hex retains its own settings. Abnormal termination can leave temporary files. Exported files and the journal are separate copies.
- The live assistant and journal search model calls use numeric loopback only. Studio cloud generation uses fixed HTTPS destinations for the selected provider. It sends the reviewed text, title, instructions, generation parameters and any intermediate summaries, without sending microphone audio. Account sign-in and model discovery contact the selected service independently. Treat transcripts and model output as untrusted text. External services and MCP clients may process or store data.
- The installer keeps versioned source directories and points `current` at the newest. To remove the launchers, quit the engine, remove `~/.local/bin/hex-helper` and `$XDG_DATA_HOME/applications/io.github.Tihulu.HexHelper.desktop` (default data home as above). The application data directory contains the journal, preferences and installed code. Back it up before removing it.
- For a model issue check `hex model list`, `hex status --json`, and `hex-helper doctor`. For audio issues check `pactl list short sources` or `wpctl status`. Desktop engine logs are in `hex-helper-run/engine.log`. Do not share token files.

## Verification

Run from the hex-helper directory.

```sh
python3 -m unittest discover -s tests -v
node tests/ui.test.cjs
```

The tests use isolated home directories, generated PCM, protocol fixtures and a presentation logic double. Exercise a physical microphone, your speech model, your window manager and your own OpenCode build separately.

[Hex Linux](https://anoma.ly/hex/linux) · [OpenCode MCP](https://opencode.ai/docs/mcp-servers/) · [MCP tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) · [Jan](https://docs.jan.ai/desktop/api-preference) · [Ollama](https://docs.ollama.com/api/openai-compatibility)

Distributed under the repository's AGPL-3.0-only license. Hex is separate software.
