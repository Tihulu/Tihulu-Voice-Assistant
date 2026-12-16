# Hex Helper 0.9.2 for Pop!_OS

Before upgrading, save your work and stop browser captions. The installer closes an idle older engine. It refuses to switch versions during an active or paused recording. The Rust edition reads existing notes and preferences from your user data directory. No change to your Hex shortcut, Jarvis assistant or OpenCode configuration is needed.

The [portable guide](PORTABLE.md) covers Windows, macOS and GPU selection. This developer preview is distributed directly. The Linux package bundles Vulkan, CPU and a starter model.

## Upgrading from 0.8.x

Select **Stop captions** and then **Save** for each active tab that has text you want to keep. After upgrading, reload the add-on and refresh those tabs so the new shutdown code is active. The desktop service can remain available. On Brave Flatpak, `~/.local/bin/hex-helper status` should report `"captionSessions":0` once the last caption session on the desktop link closes. For GPU and shared server behavior, see [Stopping captions](README.md#stopping-captions).

## Install the Linux package

After saving your work and stopping captions, run this from your download folder.

```bash
bash Hex-Helper-0.9.2-Linux-x86_64.run
```

The installer verifies the payload and installs in your user account. Use `--extract new-folder` to inspect the binaries, corresponding sources and notices first. The installer refreshes managed browser files. In Brave, reload Hex Helper at `brave://extensions` and refresh the video page. For the first install, load the unpacked add-on once as described below.

## One-line Linux install from GitHub

```bash
curl -fsSL https://raw.githubusercontent.com/Tihulu/Tihulu-Voice-Assistant/hex-helper-0.9.2/hex-plugin/install.sh | bash
```

This command uses the separate `hex-plugin` directory. No sudo is needed. It verifies the source manifest before building. On Linux x86_64 you need Bash, curl, a C compiler, tar, xz, sha256sum and internet access. This can take several minutes. The command keeps a bundled CPU runtime and starter model when upgrading. On a first install with CMake and C++ it also builds Whisper and fetches the verified starter model. When those tools are missing, use an existing local speech engine or the prebuilt package. Set `HEX_HELPER_BUILD_SPEECH=0` on the Bash side of the pipe to skip the optional build.

## GPU setup on Linux

To check or repair an existing installation with a multilingual Whisper model, stop captions and finish any recording before running this command.

```bash
curl -fsSL https://raw.githubusercontent.com/Tihulu/Tihulu-Voice-Assistant/hex-helper-0.9.2/hex-plugin/install.sh | HEX_HELPER_BUILD_GPU=1 bash
```

The installer runs a local decode using the English caption settings. A working GPU backend is reused. If necessary it builds whisper.cpp for a supported CUDA target or tries Vulkan. The optional build needs Make, a C++ compiler, internet access and a compatible driver. It can fetch a checksum-verified temporary CMake and Vulkan build files. It does not install a system driver. The offline Linux package already includes a Vulkan executable.

Look for **PASS** and the active backend at the end of the installation. For a standalone check, use `~/.local/bin/hex-helper gpu-check --english`. If it fails, look for a specific cause next to each engine. Check that the selected model still exists and supports translation. Reload Hex Helper in Brave and refresh the video page before starting a new session.

## Build the Rust program from the supplied source

From the extracted source directory containing LICENSE and hex-helper, run the following command.

```bash
bash hex-helper/bootstrap.sh
```

This checks the supplied sources against the SHA-256 manifest and builds with Cargo.lock. It reuses existing local runtimes and models. For local Whisper builds use `HEX_HELPER_BUILD_SPEECH=1 bash hex-helper/bootstrap.sh` after installing the [development dependencies](PORTABLE.md#existing-installations-and-source-builds). Linux x86_64 needs Bash, curl, tar, xz, a C compiler and internet access to obtain build dependencies. With no suitable Rust toolchain the installer can download and verify temporary official components. If needed, install build-essential from your distribution. During development you can run `bash hex-helper/install.sh` directly from a checkout.

## Try it

1. Open **Hex Helper** in Applications. English is the default on a fresh install. Select English or Turkish with the globe button. The sidebar has **Connect OpenAI** for ChatGPT sign-in and OpenAI API keys. Local Jan, Ollama and GGUF are available in the creation studio.
2. Select **Session → Audio source**. Choose microphone, computer audio or both. Choose the output explicitly if you use multiple speakers. System capture includes other apps. Use a permitted source. For local speech recognition set up Hex or choose **TIHULU Media Center** and an installed model. Use **Compute → Auto** and **Test GPU model** to check local acceleration.
3. Choose a destination and TXT, Markdown or SRT. The default destination is `~/Hex-Notlar`. Start recording. **Alt+C** opens captions. Minimize the main window while working in other apps. The optional WAV buffer applies to the current session.
4. Choose **Assistant → Actions** to make a presentation, report or interactive HTML lesson. Review the text and optional web search terms. Select sources before generating a draft. Edit in the studio, then choose **Save**.
5. Without a microphone, try **Create → Try example → Offline → Generate draft**. Open **Slides** or save an interactive HTML file. Offline mode extracts sentences. A connected model can explain and synthesize the material.
6. Run `~/.local/bin/hex-helper browsers` and follow the [browser instructions](README.md#optional-firefox-and-brave-add-ons) to load the optional add-on. Load it in each desired browser. Select ON, then click the start button on the video. Use OFF to stop. Save before closing the tab.

For background operation, run `~/.local/bin/hex-helper start`, then `~/.local/bin/hex-helper stop` when done. Run `~/.local/bin/hex-helper doctor` to check your setup. See the [user guide](README.md) for GPU discovery paths, browser limits, privacy and MCP configuration.


## Brave Flatpak

When `brave://version` shows `/app/brave/brave`, use the [Flatpak instructions](README.md#brave-installed-with-flatpak). The recommended add-on directory is `~/.var/app/com.brave.Browser/data/hex-helper/brave`. After upgrading run `~/.local/bin/hex-helper browser-repair` and check for **Connected · Flatpak**. The engine must be running. No Flatpak overrides are needed.

## Update an existing Brave add-on

1. At `brave://extensions` reload Hex Helper and refresh the video tab. Check the panel shows 0.9.2.
2. Play the intended video, open the toolbar panel and choose **Spoken language → Auto-detect** or the known spoken language.
3. For Turkish speech with `ggml-small.bin`, select **Spoken language → Turkish**, choose **Compute → Automatic**, set **English** as the target and choose **Whisper → English**. For English only, press **EN** beside the target list and leave **Also show the original** off. Try **10 sec → Start captions**. Use **Live** for immediate playback. If the browser requests a gesture, click **Start playback** on the video.
4. For German as a second target choose **Automatic · Offline** with a compatible text model such as an Argos EN → DE package. See [translation setup](README.md#turkish-speech-with-english-captions).
5. Türkçe arayüz için **TR** düğmesini kullan. Türkçe konuşmayı İngilizceye çevirmek için **Ses motoru → Media Center**, **Konuşma dili → Türkçe**, **Hedef diller → İngilizce** ve **Çeviri motoru → Whisper → İngilizce** seç. **Özgün metni de göster** ile Türkçeyi koru. **10 sn** seçip **Altyazıyı başlat** düğmesine bas. Almanca için **Media Center · Otomatik** ve uygun bir çeviri modeli gerekir.

## Caption style

Use **Aa Style** at the top of the add-on, **Session → Aa · Caption style** on the desktop, or **Aa** in the floating window. The preview updates as you edit. The browser and desktop each remember their own style. In the browser, **Distance from bottom** moves the overlay. In a floating window, move the window itself. Background opacity applies only to the box behind the letters.

**Türkçe** arayüzde eklentide **Aa Görünüm**, masaüstünde **Aa · Altyazı görünümü**, yüzen pencerede **Aa** düğmesini kullan. Puntoyu elle ayarladığında otomatik boyut kapanır. Arka planı tamamen saydam yapmak için **Arka plan → Opaklık** değerini **%0** yap. Ayarlar anında uygulanır. **Sıfırla** varsayılanları geri getirir.

## Sound during delayed playback

Save and stop your current captions before the update. Reload the add-on and refresh the video page. Choose **6 sec** for the usual delay or **10 sec** to tolerate more frequent interruptions. During a long outage, **Refilling buffer** clears automatically once enough data is available. **Live** uses the original player audio.

**Türkçe** arayüzde kısa bağlantı kesintileri için **Oynatma gecikmesi → 10 sn** seçebilirsin. Tampon biterse **Tampon yeniden doluyor** yazısı çıkar. Veri gelince oynatma kendiliğinden devam eder. **Canlı** seçeneğinde sesi sayfanın kendi oynatıcısından duyarsın.

## Automatic input selection

Use **Caption source → Automatic · DRM fallback → Start captions**. For a protected player, enable CC if available. If readable captions are missing, click **Allow computer audio once** to transcribe the output you are listening to. Other apps on the output may be included. Switching tabs ends access. See the [caption guide](README.md#captions-on-protected-players).

**Türkçe** arayüzde **Altyazı kaynağı → Otomatik · DRM desteği → Altyazıyı başlat** seç. Oynatıcıda altyazıyı aç. Okunabilir altyazı yoksa **Bilgisayar sesine bir kez izin ver** düğmesini kullan. Aynı ses çıkışındaki diğer uygulamalar da duyulabilir. Sekme değişince izin sona erer. Korumalı videoda zaman kodlu metin kullanılabilir. Bilgisayar sesi canlı işlenir ve birkaç saniye gecikebilir.
