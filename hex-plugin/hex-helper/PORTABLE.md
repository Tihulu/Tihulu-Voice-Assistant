# Hex Helper 0.9.2 · Local speech on Linux, Windows and macOS

Start with **Speech engine → Automatic** and **Compute → Automatic** in the browser. Play a video with speech, select the spoken language or Auto-detect, then press **Start captions**. On the desktop choose **TIHULU Media Center → Auto** for local Whisper. This works independently of a Hex account. Choose **TR** in the extension or the globe in the desktop app for Turkish.

**Caption appearance** is available from **Aa Style** in the add-on, **Session → Aa · Caption style** on the desktop and **Aa** in the floating caption window. Choose a typeface, point size, weight, text edge and separate colors and opacity for the words and their background. The extension also has a bottom offset. Use **Reset** to restore automatic sizing. Desktop and browser styles are saved independently.

## First use

| Package | Start | Local speech | Desktop recording |
| --- | --- | --- | --- |
| Linux x86_64 | Run the .run installer with Bash as your regular user. Open Hex Helper from Applications. | Vulkan and a separate CPU executable. Compatible installed CUDA, HIP or SYCL builds are also candidates. | PulseAudio or PipeWire |
| Windows x64 preview | Extract the entire ZIP into a folder you own. Run hex-helper.exe there. | Vulkan and CPU. An installed CUDA, HIP or SYCL executable can also be selected. | FFmpeg on PATH with DirectShow audio input |
| macOS 13.3+ preview | Extract the ZIP and open Hex Helper.app on Apple Silicon or Intel. | The bundled whisper framework supports Metal and CPU. | FFmpeg with AVFoundation and microphone permission |

Windows and Mac previews open the local interface in your default browser. They are unsigned developer builds. Platform policies can prevent opening an untrusted app. For a locally compiled version use the build instructions below. For a public release we recommend native device testing, signed packages and checks of the application and extension update paths. The Apple and Windows builds were cross-compiled. Their GUI, audio permissions, driver behavior and browser connections still require native device testing.

On compatible x86-64 machines, CPU-only mode can use the optimized AVX2 code in the bundled Vulkan executable with GPU processing disabled. The baseline CPU executable remains available if that program cannot run. A slow model may miss speech during live transcription. Try the smaller starter model or a verified GPU backend if the overlay reports that the model is falling behind.

Keep the application running for the desktop link. Video audio comes from the enabled tab and does not require FFmpeg, a microphone, or a system audio loopback device. For protected players, the add-on first tries player subtitles. Optional computer audio in the app or browser requires an OS output monitor. Windows and macOS need FFmpeg with an available loopback source such as Stereo Mix or BlackHole. Select the input explicitly. No driver is installed or changed by Hex Helper.

## Browser add-ons

Open Hex Helper once. Use `hex-helper browsers` to print the exact paths. For Brave select **Developer mode → Load unpacked** at `brave://extensions` and choose the Brave directory. In Firefox use **This Firefox → Load Temporary Add-on** at `about:debugging` and select `firefox/manifest.json` next to that directory. This Firefox build is temporary and must be loaded again after a restart.

| Platform | Brave directory |
| --- | --- |
| Linux | `~/.local/share/jarvis/hex-helper/browser/brave` |
| Brave Flatpak on Linux | `~/.var/app/com.brave.Browser/data/hex-helper/brave` |
| Windows | `%LOCALAPPDATA%\jarvis\hex-helper\browser\brave` |
| macOS | `~/Library/Application Support/jarvis/hex-helper/browser/brave` |

The Flatpak package and the portable packages use a local desktop connection with a short-lived secret. Linux also supports native messaging. Never share an installed user profile or a generated desktop.json file. Use the clean package for distribution. Stop captions and finish any recording before upgrading. Quit the old engine, start the new version, reload the add-on and refresh open video tabs.

## What Auto checks

1. The installer supplies a multilingual Whisper Tiny Q5_1 starter model. The program first looks for a model chosen in settings and existing models including those in Media Center. Tiny can mistranscribe or invent words on short clips. For better recognition, select a trusted multilingual GGML model such as `ggml-small.bin`. An explicit choice is respected. If the file moved, select Auto again.
2. The program checks installed whisper.cpp executables and bundled runtimes. Depending on the platform it can try Metal, CUDA, ROCm/HIP, SYCL and Vulkan, then a general-purpose `whisper-cli`. An installed general-purpose CLI gets a chance to use its own device before CPU mode. It is not necessary to install all of these. For Vulkan the operating system needs a compatible Vulkan loader and driver. The packaged x64 Vulkan path requires AVX2, BMI2, FMA, F16C and SSE4.2.
3. **Checking GPU** means that the first decode has not been verified yet. **GPU · Vulkan**, **GPU · CUDA** or **GPU · Metal** appears after successful inference with a selected backend. A detected card, an executable name or a request for GPU mode alone cannot confirm acceleration. Some CPU work remains during GPU speech recognition. The separate Media Center Faster-Whisper worker uses its own CUDA service.
4. **Automatic** remembers the result within the current session. When acceleration is unavailable it can use CPU. **GPU only** reports an error if acceleration cannot be verified. **CPU only** explicitly disables Whisper GPU execution. **Desktop** inherits the desktop preference. Hex CLI and external model servers manage their own hardware.
5. The same Whisper selection is used for **Whisper → English**. This mode runs an additional pass over the audio. Other target languages require text translation models. Their device selection is independent.

For an offline speech check use **Test GPU**. For direct translation, choose **AI Market → GPU & runtime → Test EN**. It sends a three-second generated signal through Whisper with Turkish input and English output. No microphone or browser capture is needed. The standalone `gpu-check` command can run before the first desktop launch. An unsuccessful test exits with a nonzero status. See [Linux GPU setup](INSTALL.md#gpu-setup-on-linux).

```sh
hex-helper media
hex-helper test-gpu
hex-helper gpu-check --english
hex-helper browser-check
```

On Windows use `.\hex-helper.exe` in the extracted folder. On macOS use `"./Hex Helper.app/Contents/MacOS/hex-helper"`. If the result is CPU, check drivers, the loaded model and available backends. If a proprietary runtime omits device evidence, Auto can use verified CPU mode. Retry in a new caption session after installing a different runtime.

## Existing installations and source builds

Place a trusted model in the application's per-user `models` directory, alongside `browser`. A separate absolute model directory can be set using `HEX_HELPER_MODELS`. Supported runtime names in the adjacent `runtimes` directory include `whisper-cli`, `whisper-cli-vulkan`, `whisper-cli-metal`, `whisper-cli-cuda`, `whisper-cli-hip`, `whisper-cli-sycl` and `whisper-cli-cpu`, with .exe added on Windows. The program can also find these on PATH. Optional absolute paths include `HEX_HELPER_WHISPER_CLI`, `HEX_HELPER_WHISPER_CUDA`, `HEX_HELPER_WHISPER_VULKAN`, `HEX_HELPER_WHISPER_METAL`, `HEX_HELPER_WHISPER_HIP` and `HEX_HELPER_WHISPER_SYCL`. Only choose binaries you trust.

Run builds from the hex-helper folder in a checkout with the repository LICENSE in its parent. Rust 1.88+ with Cargo, CMake and a C++17 toolchain are required. The build downloads pinned [whisper.cpp](https://github.com/ggml-org/whisper.cpp/tree/v1.9.5) source and a [multilingual starter model](https://huggingface.co/ggerganov/whisper.cpp) and verifies their SHA-256 digests. Network access is required at build time. Normal local recognition does not download drivers, executables or models.

- For Linux and macOS run `bash build-portable.sh`. Launch the executable from the output directory. Apple builds use the native Metal CLI with embedded shaders. The preview app uses the official upstream whisper framework and the small WAV adapter in whisper-framework.c. The framework is not required for local source builds. An existing Homebrew installation of whisper.cpp can provide whisper-cli as well.
- For a source installation on Linux run `HEX_HELPER_BUILD_SPEECH=1 bash install.sh`. A plain source installation reuses existing local runtimes and models. The prebuilt .run already contains the speech components.
- For Windows use a Visual Studio Developer PowerShell with C++ tools. Run `.\build-portable.ps1`. Launch `target\Hex-Helper-Windows\hex-helper.exe`.
- For Vulkan source builds install the Vulkan development headers, glslc and SPIRV-Headers before building. CUDA is optional when a suitable toolkit is present. If an accelerator build is skipped, check the compiler output. Linux and Windows builds include a separate CPU runtime.
- For application-only development use `cargo build --release --locked` and supply an existing speech runtime and model.

## Türkçe hızlı başlangıç

Eklentide **TR → Ses motoru → Otomatik** ve **İşlemci → Otomatik** seç. Konuşma dili için **Otomatik algıla** veya **Türkçe** kullan. İngilizce altyazı için hedefi **İngilizce**, çeviri motorunu **Whisper → İngilizce** yap. İki dili birlikte görmek için özgün metni de göster. Konuşma başlayınca ilk altyazıdan sonra etkin motor görünür. **Sadece GPU** seçildiğinde uygun motor bulunamazsa hata gösterilir. Masaüstündeki **GPU modelini dene** düğmesi mikrofon kullanmadan sınama yapar.
