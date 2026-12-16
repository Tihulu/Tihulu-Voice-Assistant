# Hex Helper 0.9.2 · Rust

A Rust desktop and command-line companion for [Hex](https://anoma.ly/hex/linux), maintained inside the Jarvis repository. Use it as an application, a headless transcription engine, or a read-only MCP server. It does not change the Jarvis assistant, Hex settings, your desktop shortcuts, or OpenCode configuration.

**Assistant → Actions** turns selected speech into a PowerPoint deck, Word report or interactive HTML lesson. Choose **Connect OpenAI** on the main screen for ChatGPT sign-in or an API key. Try it without a microphone or account by choosing **Create → Try example → Offline → Generate draft**. Open **Slides** to present or **Save** for PowerPoint and Word.

## Hardware and platform support

See the [portable guide](PORTABLE.md) for Windows, macOS, Linux, browser paths and GPU troubleshooting. The Linux package includes Vulkan, a CPU fallback and a multilingual starter model. The Windows and macOS packages are developer previews. The application remains a Rust desktop, CLI and MCP host. Local speech is provided by whisper.cpp or an installed Hex or Media Center runtime.

### Verify GPU acceleration for English subtitles

Select **AI Market → GPU & runtime → Test EN** or run `~/.local/bin/hex-helper gpu-check --english`. This offline check runs the short Turkish-to-English Whisper command against a generated signal with CPU fallback disabled. Select a multilingual GGML model. **Test GPU** checks speech recognition separately. A speech-only CUDA worker can pass that test without supporting direct translation.

Version 0.9.2 checks the libraries installed with managed Media Center CUDA runtimes in the decoder process. It retries older command lines when optional caption flags are rejected, and can disable flash attention after a failed GPU computation. The chosen command is reused for the rest of the session. If no backend is verified, Automatic can continue on CPU and reports individual runtime failures. See [GPU setup](INSTALL.md#gpu-setup-on-linux) to repair an existing installation.

## Install on Pop!_OS

Use the prebuilt package in the [installation guide](INSTALL.md) or run `bash hex-helper/install.sh` from a checkout. The installer targets your user account, adds a **Hex Helper** launcher and starts the window if a graphical session is available. Set `HEX_HELPER_NO_LAUNCH=1` for unattended installs. The local web interface, SQLite journal, audio pipeline, model clients, export code, MCP server and browser host ship in one Rust executable. The launcher runs under your user account. Before upgrading, finish recording, save your work and stop browser captions. The installer closes an idle older engine. A running or paused recording blocks the switch until you finish it. Reload the add-on and refresh open video tabs after the update.

Requirements

- Linux x86_64 with glibc 2.39+ for the prebuilt package. Source builds require a C compiler and Rust 1.88+ with Cargo. The source installer can fetch a temporary pinned toolchain for Linux x86_64. Choose bundled Whisper, use the [Hex application](https://anoma.ly/hex/linux) with a speech model or use a local Media Center installation. Media Center file import requires FFmpeg. You can use the document editor directly with text files.
- PipeWire with PulseAudio compatibility and `pactl` / `parec` (Ubuntu package `pulseaudio-utils`), or native `pw-dump` / `pw-record` (package `pipewire-bin`). The native fallback lists Audio/Source nodes. If no default is available, choose the input explicitly.
- Brave, Chrome or Chromium for an app-style window. The fallback opens your default browser. Set `HEX_HELPER_BROWSER=default` to force that path. The UI assets are local. File selection uses Zenity or KDialog when available and includes a built-in folder browser.
- If the launcher is outside your shell PATH, use `"$HOME/.local/bin/hex-helper"` in place of `hex-helper`.

## Record and monitor

1. Open Hex Helper, name the session, choose an input and set the destination. A new folder is created on first save. You can type an absolute path or a path beginning with `~/`. The default is `~/Hex-Notlar`. English is the default for new installations. The globe button switches between English and Turkish. The desktop saves the interface, live assistant target and document language independently.
2. Choose plain text, Markdown or SRT and press **Start recording**. Use **Focus** for larger captions, the downward arrow to enable or disable auto-scroll, and the flag to mark a moment. The flag uses the latest visible speech as a label. A bookmark time is relative to captured audio. It can precede a delayed transcription in arrival order. Pause releases the microphone. Resume starts a fresh stream in the same journal, excluding the gap.
3. Switch applications freely. Only the explicit copy button writes to the clipboard. The waveform shows recent input peak levels during recording. While idle it is decorative. Provisional text may change. Final segments append to disk immediately. Press **Stop & save** to drain pending audio. If all windows disconnect for about 15 seconds, a GUI-started recording stops automatically. Minimize to keep working.
4. Use **History** to find notes by title or content. **Export** creates a fresh TXT, Markdown, SRT or JSON copy. No existing note is overwritten. SRT stores speech cues only. Marks remain in the journal and other exports. For existing audio/video, choose **Transcribe file**. Use TXT or Markdown for file imports. SRT export is available for timestamped recordings and saved browser sessions.

Automatic mode uses the [Hex local streaming API](https://github.com/anomalyco/hex/blob/dev/docs/streams.md) with the model and language already loaded in Hex. Models without partials show finalized segments at pauses. Select a specific speech language or installed model ID to use the [CLI](https://github.com/anomalyco/hex/blob/dev/docs/cli.md) instead. CLI fallback continuously captures while processing short clips, 1–12 seconds plus inference time. Words crossing a hard clip boundary can be less accurate. No automatic model downloads. If a running stream fails, the session reports the error and retains finalized entries. Unfinalized audio can be lost. An input queue of 120 seconds bounds the backlog. Keep the computer awake for continuous recording.

## AI Market and caption timing

Hex Helper can transcribe and translate speech to English with multilingual whisper.cpp on its own. On Linux the packaged build includes CPU and Vulkan executables. The source installer can build the CPU backend when CMake and C++ are available. It checks for compatible installed weights first. Open **AI Market → Local models** to choose the speech model, compute preference, subtitle translator and optional English translation model. **Rescan** refreshes the inventory. In the extension, **AI · Sync** overrides model choices for the next caption session.

- **Get models** offers verified multilingual Whisper downloads and four Argos directions between English and Turkish or German. Turkish and German can use English as a pivot when both required pairs are installed. Downloads are opt-in here. Existing compatible models stay in place. Standalone Argos uses CPU and requires Python 3 with venv and pip or ensurepip. Its first activation installs CTranslate2 and SentencePiece in a private environment. Existing Media Center routes and a configured local translation server are optional.
- **GPU & runtime** separates device discovery, installed runtimes and a verified inference test. Linux x86_64 can build a backend with CMake, Make and C++ through **Build**. The build tries the installed CUDA toolkit, then Vulkan. Missing SDK files can be unpacked privately from checksum-verified Ubuntu packages. There are no system driver changes. A detected GPU alone does not establish that a specific model runs on it.
- **AI · Sync** changes reading speed and caption offset during playback. Buffered audio uses the visible video clock, the CUDA worker’s word times or whisper.cpp token bounds when available, and an estimate from sound levels otherwise. Short browser windows use a bounded three-beam search. The Media Center CUDA bridge converts 16 kHz input to the worker’s 32 kHz protocol so its pairwise downsampling preserves the original timeline. Longer text receives more reading time, within limits for each preset. Start with **Relaxed** and 10 seconds of playback delay. Move the offset toward **Earlier** if captions arrive after the voice. Live recognition can only be delayed after results arrive. Existing timed player subtitles follow the player's own timing.

## Computer sound, microphone or both

Choose **Session → Audio source**. **Microphone** is the initial setting. **Computer audio** uses the output chosen in **Audio output to capture**. The default follows your selected output at recording start. Use `--monitor ID` with an ID from `hex-helper devices` for an explicit CLI selection. **Computer + microphone** mixes these sources to mono at 16 kHz. A headset helps avoid recording speaker audio twice. The desktop asks for confirmation before capturing output. A monitor can include other apps, voices and notification sounds. Get permission from the people being recorded and stop before switching to private material.

Choose **AI Market → Local models** to select a speech model and a subtitle translator. Try **Automatic** first. Use **GPU & runtime → Test GPU** for a local inference check. **GPU only** requires evidence of GPU use. The browser has its own **Compute** setting. You can also use the Rust engine from a terminal.

```sh
hex-helper media
hex-helper test-gpu
hex-helper start --input mix --speech media --compute gpu --language tr --chunk 4 --delay 2 --format srt
hex-helper gui
hex-helper stop
```

- **Caption timing and buffer** sets a 1–12 second window for Media Center and Hex CLI. Short windows trade context for latency. The 0–30 second minimum delay holds the floating caption until that much time has elapsed after the audio segment. Recognition time still applies. Desktop audio and video keep playing. The browser add-on below can hold video playback.
- The model list reads `~/.config/tihulu-tv-center/ai-settings.json`, including `model_path` and `model_dir`, and the usual `~/.local/share/tihulu-tv-center` and TIHULU model roots. For extra whisper.cpp weights, set `HEX_HELPER_MODELS` to an absolute, trusted directory. Use `TIHULU_ASSET_HOME` for an alternate Media Center home. Assets are read in place. The helper leaves existing models untouched. The prebuilt package supplies a separate multilingual Tiny model as a fallback.
- For GGML, Auto tries installed accelerator builds, the packaged backend and a standard whisper-cli. A successful decode with the backend selection log establishes the active GPU. CPU mode uses the explicit -ng flag. See [runtime discovery](PORTABLE.md#what-auto-checks).
- For Faster-Whisper Large v3 Turbo it expects the verified Media Center model, its managed CUDA runtime and a trusted installed Media Center package. If discovery misses the package, set `TIHULU_MEDIA_PACKAGE` to the absolute folder containing both `tv_center` and `textcenter` and restart the engine. This option starts Media Center's existing Python worker locally with offline model loading. It keeps the model warm for a session. The standalone whisper.cpp backend works without Python.
- The subtitle engine and the text generation provider are independent. GPU offloading for the managed llama.cpp model needs a GPU build of `llama-server`. A separate Jan, Ollama or LM Studio server controls its own hardware use.

## Optional Firefox and Brave add-ons

Run `hex-helper browsers` to print the installed paths. On a standard Linux installation, use the following locations. The installer writes per-user [native messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging) manifests for Firefox, Brave and Chromium. It does not activate extensions. Set `HEX_HELPER_NO_HOSTS=1` during installation to skip writing these manifests.

### Brave installed with Flatpak

For a profile under `~/.var/app/com.brave.Browser/`, use the Flatpak build. The installer detects that directory and places the add-on in Brave's data folder. It works through a running Hex Helper engine. There is no native messaging host inside the Flatpak and no need to change its sandbox permissions.

1. Save your work and stop any running caption sessions. Install 0.9.2 and open Hex Helper. Alternatively run `~/.local/bin/hex-helper browser-repair` to prepare the files and start the engine without opening the desktop window.
2. Open `brave://extensions`. Reload the existing unpacked extension first if you already have one. It can switch to **Connected · Desktop link** when the native host is missing.
3. For the dedicated build use **Developer mode → Load unpacked**. In the file chooser press **Ctrl+L** and enter `~/.var/app/com.brave.Browser/data/hex-helper/brave`. The two builds share an extension ID. If Brave reports a duplicate, save any unsaved captions and remove the previous unpacked copy first. Removing it may reset the panel preferences. Allow access to `http://127.0.0.1/*` for the local connection.
4. Refresh the video tab. The panel should show **Connected · Flatpak** as soon as the engine responds. **OFF** refers to caption playback. Press **Start captions**. If Hex Helper was closed, reopen it and press **Retry connection**.
5. For verification, `~/.local/bin/hex-helper browser-check` displays the discovered folders and checks for a running engine and its connection files. Look for `flatpakLinkReady` and `flatpakBrave`. The panel performs the actual connection check. Never share `desktop.json` or `engine.json`.

The extension background and popup access the existing loopback listener at a random port. The installed extension directory holds a per-launch, caption-only key. The server verifies the host, extension origin when provided, and key. The extension verifies the response before sending tab audio. The desktop API key stays outside the browser add-on. The caption route supports model availability, speech, timed text, translation updates, an explicit archive save and closing a caption session. The popup can request a one-use computer audio permit from the desktop link. Idle sessions expire. To disable the desktop link start the engine with `HEX_HELPER_DISABLE_DESKTOP_LINK=1`. Standard native messaging is still available in the regular build.

### Captions on protected players

Choose **Caption source → Automatic · DRM fallback** and press **Start captions**. The add-on watches for an attached MediaKeys object, an encrypted-media event, a missing capture interface or a rejected capture. The badge shows DRM only for the first two signals. A player can restrict access without identifying the reason.

| Available input | What happens | Timing |
| --- | --- | --- |
| Ordinary video audio | Recognition and optional translation run locally with the selected engines. | Live or delayed playback at 6, 10 or 16 seconds |
| Player subtitles | The add-on looks for readable subtitle and caption tracks. It matches language codes such as en-US to EN. Existing target tracks take priority. | Follows the video clock. The selected delay sets the maximum text lookahead when future cues are available. |
| Computer audio | Open the popup and choose **Allow computer audio once**. On a working text track, use **Switch to computer audio…** first. The desktop engine reads the selected output monitor. | Live recognition in three-second blocks, plus model and translation time |

You can also select **Player subtitles** directly, including with the desktop engine closed. Enable CC in the player if its timed text loads on demand. Hex Helper keeps checking while it waits. A missing target language needs a text translator such as Argos, NLLB, MADLAD or the selected desktop model. Whisper translation requires audio. Translated and original cues stay aligned when you seek. The add-on restores the track modes it changed when you stop. Upcoming cues may be translated in advance. Saving only includes cues shown during playback.

For **Computer audio · live**, keep the updated desktop engine running and turn on the video sound. In **Session**, choose the output you are listening to. The monitor may include music, notifications and other people on the same output. Use it only with permission. The browser cannot select a microphone or receive raw system audio. A local API configured for translation can forward text to its provider. Pausing, seeking and muting the player suspend capture. Switching tabs, navigating, finishing playback or stopping captions ends the grant. A disconnected playback session times out after four seconds even if the decoder is busy. Reopen the popup to grant access again. No browser permission is saved for future sessions.

The add-on does not fetch manifests, license keys or protected audio/video segments. It leaves protected playback in the original player and never buffers a protected video copy. Some sites expose neither readable timed text nor audible output to other applications. A video inside a separate frame, closed shadow tree or native full-screen view may be inaccessible. If the add-on cannot find the video, try **Computer audio** in the standalone app for permitted material. No input can guarantee subtitles on every service.

### Stopping captions

**Stop captions** releases tab audio capture and any replay buffer immediately. The extension asks the engine to cancel pending work and waits for confirmation. It warns if shutdown could not be confirmed. Speech and translation workers owned by this session exit, including a CUDA worker that's still loading or waiting for the next chunk. The tab keeps its finished lines so you can select **Save** before refreshing. Other tabs and recordings keep running.

The desktop connection expires an abandoned session after about 12 seconds without activity. A native streaming connection cancels on disconnect. The desktop service can stay open for the next session. When using the desktop link, run `~/.local/bin/hex-helper status` and check `captionSessions`. This counts sessions on that link. It excludes direct native hosts and describes no GPU allocations. For a separate local model server the helper closes its translation request. The server controls whether it unloads a shared model. The browser may also retain memory for ordinary video playback.

To check lifecycle behavior on Linux after a debug build, run `python3 tests/test_caption_stop.py -v` and `node tests/stop_bridge.test.cjs`. Set `HEX_TEST_BIN` to an absolute path for another build. These tests use private temporary data and stand-in worker processes. They check process exit and connection cleanup without requiring GPU hardware.

## Caption appearance

Select **Aa Style** (Turkish **Aa Görünüm**) in the extension, even while the video is playing. Use **Cinema**, **High contrast** or **Reset**. Adjust font, bold weight, outline or shadow, size (10–44 pt), text and box colors, their independent opacity and the bottom offset. At zero background opacity the video shows through. Automatic sizing follows the video width. Very long cues may shrink to fit the visible player. Desktop captions have the same appearance options via **Session → Aa · Caption style** or the floating **Aa** button. Move the floating window directly to reposition it. The desktop and each browser profile save styles separately. Style changes keep the current session running and leave plain text and SRT exports unchanged.

### Video and language settings

**Audio continuity in 0.9.2.** Chromium can timestamp adjacent Opus packets with small gaps or overlaps. This can cause periodic clicks during delayed playback. For its own compatible streaming WebM recordings, Hex Helper now measures packet durations in audio samples and places the intervening video frames on the same timeline before appending them to the player. The encoded audio and video stay intact. Other muxers retain the browser's original timing. Live mode uses the original player.

**Buffering.** With a 6, 10 or 16 second delay, a short interruption in the source can use the audio and video already buffered. If that reserve runs out, **Refilling buffer** appears while the player builds up about 3.5 seconds of playable material. The last part of the video can play with less. When the source resumes without a playing event, the capture now follows the advancing media clock. Pausing manually still stops both players. After an interruption the actual delay can be shorter than the selected starting delay. For an unstable connection try 10 or 16 seconds. Use **Live** to keep playback in the original player and show captions as they arrive.

1. In Brave open `brave://extensions`, enable Developer mode and choose **Load unpacked**. Select `~/.local/share/jarvis/hex-helper/browser/brave`. In Firefox 142+ open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on**, and select `~/.local/share/jarvis/hex-helper/browser/firefox/manifest.json`. This [temporary Firefox installation](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/) lasts until a browser restart. These development builds are unsigned. Reload after upgrades. Sandboxed browsers may be unable to reach a native host.
2. After an upgrade, reload the add-on in the browser's extension manager and refresh the video page. The panel should show **0.9.2**. Start a video in a regular tab. On YouTube wait for the intended video, then open the Hex Helper toolbar icon. The add-on prefers the visible main player. There is no all-sites permission.
3. **EN / TR** switches the panel and player controls. New installations start in English. Each browser remembers its settings separately from the desktop. **Spoken language → Auto-detect** uses the recognizer's language when available, then estimates it from recognized text. Short utterances can be ambiguous. Select the language manually to guide the recognizer and translator. The 100 selectable inputs reflect Whisper language codes. Actual coverage depends on the loaded speech model.
4. **Speech engine → Automatic** tries a compatible Media Center model with the **Compute** setting from the popup. **Automatic** can fall back to CPU or retry with Hex. **GPU only** prevents CPU and Hex fallback. **Desktop** inherits your desktop device choice. Select **Media Center** or **Hex CLI** to require one backend. The desktop speech settings are unchanged. The panel checks the native connection before you start.
5. **Original only** leaves translation off. Select **EN** beside **Target languages** for English only. **EN + TR** selects two languages. You can add up to six of the 32 targets. **Also show the original** includes the source alongside translations. With that option off, an unavailable or pending translation leaves a gap. The add-on excludes the source from both display and Save unless it is itself a target. If automatic detection is uncertain, set **Spoken language** manually.
6. **Translation engine → Automatic · Offline** tries installed Argos routes, NLLB and MADLAD in that order. When English is requested and text translation is unavailable it can use the current multilingual whisper.cpp speech model. Choose **Whisper → English** to use that path directly. Other explicit engine selections use only the selected service. **Desktop model · Jan / local API** sends subtitle text to the model and loopback port saved in Hex Helper. That server must accept OpenAI-compatible chat completions without a key. Its operator may forward text to the cloud. The extension cannot specify endpoints, access account keys or query the journal.
7. For ordinary video capture choose **6 sec → Start captions**. A progress indicator covers the video during warm-up. Press **Start playback** only if asked for an audio gesture. The page player pauses briefly during setup, then plays muted ahead of the visible player. A rolling WebM buffer uses the decoded [media stream](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/captureStream) and [MediaSource](https://developer.mozilla.org/en-US/docs/Web/API/MediaSource) in memory. This also handles accessible `blob:` players without requesting their URL again. Recognition uses approximately three-second chunks. Delay is approximate and can increase while loading a model. Choose 10 or 16 seconds for slower inference. Pause with the overlay controls and seek with the page player. Seeking refills the buffer. Stopping returns to the current page position, which may be ahead.
8. **Live** avoids video re-encoding and shows captions as results arrive. In buffered mode a replay error can switch to Live with a notice. When direct capture is restricted, see [protected players](#captions-on-protected-players). Some full-screen and picture-in-picture modes hide overlays. If the main video replaces an ad or the page changes, start again. On a silent capture check the signal indicator and try the standalone app's **Computer audio** option for permitted content.
9. Choose **Stop captions → Save** before closing or refreshing to keep timed text and the page title in **History**. The tab holds unsaved captions in memory. A single save is limited to 12,000 entries and 900 KB. Save longer recordings in sections. From History export SRT or use the assistant actions. MCP sharing is off by default.

If a regular browser reports a missing native host, run `~/.local/bin/hex-helper browser-repair`. For a custom profile, pass `--profile-path` followed by the full Profile Path from `brave://version`. This repairs managed files and leaves unrelated records untouched. On Flatpak use the separate build above. The expected Brave extension ID is `bccidkieaiejhikfjhdgonejgnbldjbp`. For local model discovery run `~/.local/bin/hex-helper media`. The add-on runs under the browser's environment, so custom model paths need to be visible to the browser as well as your shell.

### Turkish speech with English captions

After upgrading from 0.8.x, reload the browser extension and refresh the tab. The first run turns off the old default **Also show the original** and sets the previous automatic translator to the desktop default. To see the source again, enable it explicitly.

1. Choose **Automatic** for speech. Set **Spoken language → Turkish**. Choose a multilingual model such as `ggml-small.bin` in **AI · Sync**.
2. Press **EN** next to **Target languages**. Select **Whisper → English**, a playback delay of **10 sec** and **Start captions**. With a compatible multilingual whisper.cpp model, English-only output uses a single audio pass with `--translate`. English-only and Turbo files cannot perform that translation. Keep original model names.
3. For **English + German**, select **Automatic · Offline**. An Argos **EN → DE** package can translate the English speech result to German. The English pass runs once per cue even if German is first. A direct translation package or an installed multilingual text model can also handle that pair. Each missing target is reported separately. An explicit Whisper selection supports English only.

For two languages the source and completed translation share a timed cue. Stop cancels pending work. Save keeps only the requested text available at that point. The add-on keeps audio out of the journal and removes temporary audio files when each process returns.

The desktop command `~/.local/bin/hex-helper media` reports the translation package, managed AI runtime, language pairs and multilingual Whisper capability. The panel checks the selected speech model and compute preference. Worker discovery includes `~/.local/opt/tihulu-media-stable/current/py` independently of the CUDA speech module. Each runtime uses its own profile, including the stable preview profile when available. Argos packages normally live under `~/.local/share/argos-translate/packages`. NLLB and MADLAD live under `translator-models` in the configured model directory. Setup markers indicate installed assets. They cannot guarantee inference or language-pair support. Use AI Market for supported language pairs or reuse additional Media Center models. The extension never downloads weights or uses DeepL keys.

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

1. Open a session. Click **Create** in the header or a document action under **Assistant**. Only the currently visible finalized lines are copied into the studio. If you have filtered the transcript, clear the filter to include everything. **Use visible lines** refreshes this snapshot. **Add session** searches your journal and appends a different note. **Open** accepts UTF-8 TXT, Markdown and Hex Helper draft JSON.
2. Review and edit the source. **Mask sensitive details** replaces common email, telephone and key patterns in the title, source and instructions. It may miss private information or replace measurement numbers. Inspect the result. The original transcript remains unchanged. The studio accepts 90,000 characters and 3,200 passages per request.
3. Choose a connection below. With a model, select a writing style, output language, section target and audience. Choose **Research and lab** for methods, units and uncertainties, **Lesson and study notes** for examples and questions, **Decisions and tasks** for follow-ups, or **Engineering and OpenCode** for implementation tasks. Offline mode uses original sentences and leaves model-only controls disabled.
4. **Generate draft** uses one shared result for all outputs. Before model generation, review the destination and request count. Long sources are summarized in groups of about 9,600 characters followed by one synthesis request. Context limits, charges and language quality depend on your model. Stop generation to prevent later requests. A request already delivered may still run. Closing the studio panel leaves generation running in the application.
5. In **Report**, expand a source number to check the original passage. A valid number does not verify a claim. Use the pencil to change headings, body text, slide bullets, speaker notes, references and tasks or reorder sections. In **Slides**, use the on-screen arrows or keyboard left and right while the viewer is focused. **Full screen** hides the notes.
6. Use **Save** to choose a destination. Each save creates an independent file. Reopen a JSON draft to continue editing after restarting. Unsaved drafts are held in the app window.

| Output | Contents |
| --- | --- |
| PowerPoint PPTX | Editable widescreen slides, light or dark theme, speaker notes and action items. Up to four points fit on each page. Long slide text may be shortened visually. Full paragraphs and points stay in the notes. |
| Word DOCX | Report with headings, paragraphs, action list and optional cited excerpts |
| HTML | Standalone interactive lesson, review cards, local narration, source links and print view |
| Markdown and TXT | Markdown report for note apps and a plain-text brief |
| OpenCode MD | A task brief to review before using in a code project. No command execution |
| JSON draft | Editable document including **all** source passages. Keep this file private |

### Research and interactive HTML

Choose **Assistant → Actions → Make slides**, **Write report** or **Research and create interactive HTML**. Each action opens a snapshot of the visible recording for review, then opens the corresponding view once generation finishes. For a smaller scope, select the last lines or bookmarked speech in the task selector. Continue recording while editing. Refresh the snapshot to include later lines.

1. Expand **Research and add online sources** on the source tab. Review the query. Searching is a separate operation that sends the query to the chosen service. It never silently uploads the recording. Wikipedia provides introductions, Crossref supplies scholarly metadata and available abstracts, and [OpenAI web search](https://developers.openai.com/api/docs/guides/tools-web-search) uses a compatible model and an OpenAI API key. The latter can incur API charges. The ChatGPT connection is available for document generation.
2. Inspect the returned links. Select up to eight sources. The studio uses the selected excerpts, without crawling arbitrary URLs. A local model can combine them with the transcript. With no model, the app selects sentences and appends source excerpts. Review any generated claims, dates and references. Web labels such as **W1** and numbered transcript passages refer to separate source lists.
3. Generate, edit, then export **Interactive lesson · HTML**. The file runs locally, including the outline, keyboard navigation, expandable questions, source links, presentation mode and print view. Narration uses a matching local speech synthesis voice, when available. External links open only on click. Enabling evidence embeds referenced transcript text. A saved JSON draft contains every passage and the selected web excerpts.

Example for a local model with a separate online literature query

```sh
hex-helper compose --id SESSION_ID --provider local --port 1337 --model MODEL_ID --mode class --lang tr --research "speech intelligibility reverberation" --search-engine crossref --allow-search --format slides --format web --format report
```

CLI search includes the returned results automatically. Use the GUI for individual source selection. A local generation provider keeps the transcript on the configured local server. Check whether that server in turn uses external providers.

### Connect a model

The studio has a separate connection selector. Changing it does not change the microphone engine, local live assistant or MCP permissions. There is no automatic cloud fallback. You can list models where the provider offers a catalog, or enter an exact text model ID. Check model access, project billing and quota with your provider. Cloud requests can cost money. No actual provider account or subscription is included.

| Option | How to connect |
| --- | --- |
| Offline | No model. A separate web search contacts the selected service only on confirmation. Selects sentences for an initial outline. It cannot translate or synthesize new conclusions. |
| Jan, Ollama, LM Studio, custom | Start an OpenAI-compatible local API. Default ports are 1337, 11434 and 1234 respectively. Enter a key if required. Discover or enter the model ID. Check whether a local server relays data. |
| Start here | Use an installed `ollama` with local models or `llama-server` with a trusted GGUF file. Hex Helper starts its own process on a loopback port and requests local-only Ollama mode. Allow time for loading, then list models. With GGUF, use the preset alias `hex-helper`. Stop this process from the same panel or quit the engine. Existing servers stay untouched. |
| OpenAI API | Click **Connect OpenAI → Use OpenAI API key**. Enter a key, choose or type a Responses API model ID and confirm generation. API usage is billed separately. |
| ChatGPT | Choose **Continue with ChatGPT**, sign in and grant eligible plan usage. The open-source OAuth flow uses a separate host ID, PKCE, verified ID tokens and the Responses API. Review [usage](https://chatgpt.com/settings/usage). You may also select OpenAI API key billing separately. |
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

For automation, `watch` emits JSON lines with status, drafts and finalized entries. Use `read ID --after SEQ` to resume from a stored sequence. Poll `status` for completion. Check the final state to verify that capture succeeded. `devices`, `list` and `read` need a running engine. It binds a random IPv4 loopback port. Its owner-only discovery file is `$XDG_RUNTIME_DIR/hex-helper-run/engine.json`, with the data directory as fallback. Treat its bearer token as private. Local clients can POST JSON objects to `/api/status`, `/api/start`, `/api/read`, `/api/mark`, `/api/pause`, `/api/resume` and `/api/stop` with that bearer token. Example request bodies are `{"settings":{"title":"Trial","fmt":"txt"}}`, `{"id":"…","after":0}` and `{"label":"Important"}`. Use the CLI or MCP for third-party integrations.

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

- Obtain the necessary permission before recording other people. Check the selected input. Hardware and virtual inputs may carry other audio. System or mixed capture includes all audio routed to the chosen output. Desktop and browser capture can run independently. Stop both when finished.
- The journal and settings live in `$XDG_DATA_HOME/jarvis/hex-helper`, by default `~/.local/share/jarvis/hex-helper`. Plaintext is stored with user-only permissions on filesystems that honor POSIX modes. Files exported to synced folders may be uploaded by other software. **Remove from history** drops the journal entry and MCP visibility, leaving independent files in place. It is not secure erasure.
- Persistent audio clips require an enabled buffer and an explicit save. The optional buffer uses ordinary process memory and may be subject to OS swap. CLI transcription uses temporary WAV files under `/dev/shm`, removed on normal completion. Hex retains its own settings. Abnormal termination can leave temporary files. Exported files and the journal are separate copies.
- The live assistant and journal search model calls use numeric loopback only. Studio cloud generation uses fixed HTTPS destinations for the selected provider. It sends the reviewed text, title, instructions, selected excerpts, generation parameters and any intermediate summaries. The speech engine handles audio separately. Account sign-in and model discovery contact the selected service independently. Treat transcripts and model output as untrusted text. External services and MCP clients may process or store data.
- The installer keeps versioned application directories and points `current` at the newest. To remove the launchers, quit the engine, remove `~/.local/bin/hex-helper` and `$XDG_DATA_HOME/applications/io.github.Tihulu.HexHelper.desktop` (default data home as above). The application data directory contains the journal, preferences and installed code. Back it up before removing it.
- To remove browser integration, unload the installed add-ons, quit the engine, remove the managed Flatpak add-on folder `~/.var/app/com.brave.Browser/data/hex-helper/brave` if present, and remove only the Hex Helper manifest `io.github.tihulu.hex_helper.json` in `~/.mozilla/native-messaging-hosts/`, `~/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/` and `~/.config/chromium/NativeMessagingHosts/` as applicable. Check `hex-helper browser-check` for other registered directories, including browser channels and a custom XDG configuration home.
- For a model issue check `hex model list`, `hex status --json`, and `hex-helper doctor`. For audio issues check `pactl list short sources` or `wpctl status`. Desktop engine logs are in `hex-helper-run/engine.log`. Do not share token files.

## Verification

Run from the hex-helper directory.

```sh
cargo build --locked
cargo test --locked
python3 -m unittest discover -s tests -v
node tests/audio_clock.test.cjs
node tests/ui.test.cjs
node tests/browser_link.test.cjs
```

The browser link test uses Node 20+, a simulated extension port, real loopback requests to an isolated Rust engine and fixtures for the speech model and Flatpak filesystem. It covers the missing-host error, the dedicated Flatpak build, plaintext subtitle delivery, translation events, save, and rejection of unauthorized requests.

With FFmpeg and Playwright installed, run `python3 tests/browser_qa.py` for a local split-track MediaSource test, including seeking, replay, translated captions and a journal save. Set `HEX_TEST_BROWSER` to a Chromium executable if needed. The test simulates the WebExtension port and local speech and translation providers.

Run `python3 tests/playback_qa.py` for a continuous-tone test with interrupted media delivery. An AudioWorklet checks for abrupt changes between samples of a 440 Hz tone before the first stall. The test also checks the replay level, brief and longer source stalls, recovery, low frame rates and user pause. The input is generated locally. The speech and messaging replies are simulated.

The Chromium tests also attach a real Clear Key MediaKeys object to a local unencrypted sample, trigger a late encrypted event, and simulate access denial. Run `python3 tests/monitor_qa.py` on Linux with Playwright, Chromium and FFmpeg for the popup, permission, monitor, overlay and Save path. The default monitor test supplies generated sound and substitutes the speech command. No commercial site or physical input is required.

Python and Node are optional test drivers. Set HEX_TEST_BIN to an absolute binary path when using a nonstandard build directory. Tests use isolated home directories, generated PCM, subprocess fixtures, OAuth cancellation and a simulated UI. They do not verify a paid account, real GPU, model quality or a signed browser installation. Exercise a physical microphone, your speech model, your window manager and your own OpenCode build separately.

[Hex Linux](https://anoma.ly/hex/linux) · [OpenCode MCP](https://opencode.ai/docs/mcp-servers/) · [MCP tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) · [Jan](https://docs.jan.ai/desktop/api-preference) · [Ollama](https://docs.ollama.com/api/openai-compatibility)

Distributed under the repository's AGPL-3.0-only license. Hex is separate software.
