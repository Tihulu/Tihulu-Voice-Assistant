# Hex Helper

A small Linux companion for [Hex](https://anoma.ly/hex/linux), maintained inside the Jarvis repository. Use it as an application, a headless transcription engine, or a read-only MCP server. It does not change the Jarvis assistant, Hex settings, your desktop shortcuts, or OpenCode configuration.

## Install on Pop!_OS

Use the download command in the branch's installation guide or run `bash hex-helper/install.sh` from a checkout. The installer targets your user account, adds a **Hex Helper** launcher and starts the window if a graphical session is available. Set `HEX_HELPER_NO_LAUNCH=1` for unattended installs. No root privileges, pip environment or Node runtime are required. Close any running engine before upgrading. An existing engine continues running its original code until restarted.

Requirements

- Linux, Python 3.10+ with SQLite, and the [Hex application](https://anoma.ly/hex/linux) with an installed speech model. Run Hex once and choose a model that supports your language.
- PipeWire with PulseAudio compatibility and `pactl` / `parec` (Ubuntu package `pulseaudio-utils`), or native `pw-dump` / `pw-record` (package `pipewire-bin`). The native fallback lists Audio/Source nodes. If no default is available, choose the input explicitly.
- Brave, Chrome or Chromium for an app-style window. The fallback opens your default browser. Set `HEX_HELPER_BROWSER=default` to force that path. The UI assets are local. File selection uses Zenity or KDialog when available and includes a built-in folder browser.
- If the launcher is outside your shell PATH, use `"$HOME/.local/bin/hex-helper"` in place of `hex-helper`.

## Record and monitor

1. Open Hex Helper, name the session, choose an input and set the destination. A new folder is created on first save. You can type an absolute path or a path beginning with `~/`. The default is `~/Hex-Notlar`. Switch between English and Turkish with the globe button.
2. Choose plain text, Markdown or SRT and press **Start recording**. Use **Focus** for larger captions, the downward arrow to enable or disable auto-scroll, and the flag to mark a moment. The flag uses the latest visible speech as a label. A bookmark time is relative to captured audio. It can precede a delayed transcription in arrival order. Pause releases the microphone. Resume starts a fresh stream in the same journal, excluding the gap.
3. Switch applications freely. Only the explicit copy button writes to the clipboard. The waveform shows recent microphone peak levels during recording. While idle it is decorative. Provisional text may change. Final segments append to disk immediately. Press **Stop & save** to drain pending audio. If all windows disconnect for about 15 seconds, a GUI-started mic session stops automatically. Minimize to keep working.
4. Use **History** to find notes by title or content. **Export** creates a fresh TXT, Markdown, SRT or JSON copy. No existing note is overwritten. SRT stores speech cues only. Marks remain in the journal and other exports. For existing audio/video, choose **Transcribe file**. Hex CLI returns continuous text without segment times, so file imports do not support SRT.
5. The assistant tab can summarize, extract action items, clean up, translate, or answer questions. Use Jan, Ollama, LM Studio, or a custom local port. Run the server, choose its port, supply a key if required, and click the refresh button to discover models. Select a model ID or type it. A model receives text only when you press **Send to model**. Save the response as a separate Markdown file. The API key lives in the current window and is not saved by the application. Long transcripts over 60,000 characters require a shorter scope. The model's own context limit also applies.

Automatic mode uses the [Hex local streaming API](https://github.com/anomalyco/hex/blob/dev/docs/streams.md) with the model and language already loaded in Hex. Models without partials show finalized segments at pauses. Select a specific speech language or installed model ID to use the [CLI](https://github.com/anomalyco/hex/blob/dev/docs/cli.md) instead. CLI fallback continuously captures while processing short clips, usually 3–8 seconds plus inference time. Words crossing a hard clip boundary can be less accurate. No automatic model downloads. If a running stream fails, the session reports the error and retains finalized entries. Unfinalized audio can be lost. An input queue of 120 seconds bounds the backlog. Keep the computer awake for continuous recording.

## Engine and shortcuts

The following commands share one user-owned process. Only one recording or import can run at a time.

```sh
hex-helper doctor
hex-helper engine                      # foreground server, idle until explicitly started
# In another terminal, or without the above command to auto-start a background server
hex-helper start --title "Lab notes" --folder "$HOME/Hex-Notlar" --format md
hex-helper watch --text                # Ctrl+C stops the viewer only
hex-helper mark "Follow up on the calibration"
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
- The helper does not archive microphone audio. CLI mode uses temporary WAV files under `/dev/shm`, removed on normal completion. Hex retains its own settings. Abnormal termination can leave temporary files. Exported files and the journal are separate copies.
- Model requests use numeric loopback only, without proxies or redirects. The selected provider or an MCP client may forward text to external services. Check its configuration. Treat transcripts and model output as untrusted text.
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
