# Hex Helper 0.5.2 for Pop!_OS

Before upgrading, finish recording and choose **Engine status → Quit engine**. The Rust edition reads existing notes and preferences from your user data directory. No change to your Hex shortcut, Jarvis assistant or OpenCode configuration is needed.

## Install from the Jarvis branch

```bash
curl -fsSL https://raw.githubusercontent.com/Tihulu/Tihulu-Voice-Assistant/refs/heads/feat/hex-helper/hex-helper/bootstrap.sh | bash
```

The launcher downloads a pinned source revision, checks SHA-256 digests, builds with Cargo.lock and installs to your user account. Allow a few minutes on the first build. Linux x86_64 needs Bash, curl, tar, xz, a C compiler and internet access. With no suitable Rust toolchain, the installer downloads and verifies temporary official components. If needed, install `build-essential` from your distribution. An existing checkout can use `bash hex-helper/install.sh` directly. The optional prebuilt package includes the executable and skips the build. No system-wide installation is required.

## Try it

1. Open **Hex Helper** in Applications. English is the default on a fresh install. Select English or Turkish with the globe button. The sidebar has **Connect OpenAI** for ChatGPT sign-in and OpenAI API keys. Local Jan, Ollama and GGUF are available in the creation studio.
2. Select **Session → Audio source**. Choose microphone, computer audio or both. Choose the output explicitly if you use multiple speakers. System capture includes other apps. Use a permitted source. For local speech recognition set up Hex or choose **TIHULU Media Center** and an installed model. Try **GPU → Test GPU model** for a configured CUDA runtime.
3. Choose a destination and TXT, Markdown or SRT. The default destination is `~/Hex-Notlar`. Start recording. **Alt+C** opens captions. Minimize the main window while working in other apps. The optional WAV buffer applies to the current session.
4. Choose **Assistant → Actions** to make a presentation, report or interactive HTML lesson. Review the text and optional web search terms. Select sources before generating a draft. Edit in the studio, then choose **Save**.
5. Without a microphone, try **Create → Try example → Offline → Generate draft**. Open **Slides** or save an interactive HTML file. Offline mode extracts sentences. A connected model can explain and synthesize the material.
6. Run `~/.local/bin/hex-helper browsers` and follow the [browser instructions](README.md#optional-firefox-and-brave-add-ons) to load the optional add-on. Load it in each desired browser. Select ON, then click the start button on the video. Use OFF to stop. Save before closing the tab.

For background operation, run `~/.local/bin/hex-helper start`, then `~/.local/bin/hex-helper stop` when done. Run `~/.local/bin/hex-helper doctor` to check your setup. See the [user guide](README.md) for GPU discovery paths, browser limits, privacy and MCP configuration.


## Brave Flatpak

When `brave://version` shows `/app/brave/brave`, use the [Flatpak instructions](README.md#brave-installed-with-flatpak). The recommended add-on directory is `~/.var/app/com.brave.Browser/data/hex-helper/brave`. After upgrading run `~/.local/bin/hex-helper browser-repair` and check for **Connected · Flatpak**. The engine must be running. No Flatpak overrides are needed.

## Update an existing Brave add-on

1. At `brave://extensions` reload Hex Helper and refresh the YouTube tab. Check the panel shows 0.5.2.
2. Play the intended video, open the toolbar panel and choose **Spoken language → Auto-detect** or the known spoken language.
3. For Turkish speech with `ggml-small.bin`, select **Media Center → Turkish**, set **English** as the target and choose **Whisper → English**. Enable **Also show the original**. Try **10 sec → Start captions**. Use **Live** for immediate playback. If the browser requests a gesture, click **Start playback** on the video.
4. For German as a second target choose **Media Center · Automatic** with a compatible text model such as an Argos EN → DE package. See [translation setup](README.md#turkish-speech-with-english-captions).
5. Türkçe arayüz için **TR** düğmesini kullan. Türkçe konuşmayı İngilizceye çevirmek için **Ses motoru → Media Center**, **Konuşma dili → Türkçe**, **Hedef diller → İngilizce** ve **Çeviri motoru → Whisper → İngilizce** seç. **Özgün metni de göster** ile Türkçeyi koru. **10 sn** seçip **Altyazıyı başlat** düğmesine bas. Almanca için **Media Center · Otomatik** ve uygun bir çeviri modeli gerekir.
