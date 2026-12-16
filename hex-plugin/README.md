# Hex Helper 0.8.1

A standalone build of the caption extension and its local Rust companion. This directory has its own installer, source, tests and license. Use this folder for the 0.8.1 version.

## Linux x86_64 · Tek komutla kurulum

```bash
curl -fsSL https://raw.githubusercontent.com/Tihulu/Tihulu-Voice-Assistant/hex-helper-0.8.1/hex-plugin/install.sh | bash
```

Önce açık kaydı bitir, altyazıları kaydet ve durdur. Betik kodu doğrular ve kullanıcı hesabında derler. Sistem paketlerini değiştirmez. Bash, curl, tar, xz, sha256sum ve C derleyicisi gerekir. Mevcut ses modeli korunur. CMake ve C++ varsa ilk kurulumda Whisper ve küçük bir model de hazırlanır. Kurulumdan sonra `brave://extensions` üzerinden Hex Helper’ı yeniden yükle ve video sekmesini yenile. İlk kurulumda geliştirici modunu açıp paketlenmemiş eklenti klasörünü seç.

**Aa Görünüm** ile yazı tipini, puntoyu, kalınlığı, gölgeyi veya konturu, renkleri, yazı ve arka plan opaklığını ve videodaki konumu ayarla. Masaüstünde **Aa · Altyazı görünümü** veya yüzen pencerede **Aa** düğmesini kullan. Kısa ağ kesintilerinde daha fazla tampon için **10 sn** seçeneğini dene.

## Altyazıyı durdurma

**Altyazıyı durdur** seçili sekmenin ses yakalamasını, bekleyen ses parçalarını ve Hex Helper’ın o sekme için başlattığı konuşma ve çeviri işlemlerini sonlandırır. Yazılar **Kaydet** düğmesi için sekmede kalır. Diğer sekmeler ve masaüstü motoru çalışabilir.

Brave Flatpak bağlantısında `~/.local/bin/hex-helper status` çıktısındaki `captionSessions` açık oturum sayısıdır. Son sekmeyi durdurduğunda bu sayı sıfıra iner. Bağımsız bir model sunucusu kendi belleğini yönetir. Durum sayacı ekran kartı belleğini ölçmez.

## Installation and testing

Save your work, finish recording and stop captions before upgrading. Inspect [the installer](install.sh) or use the command above. The online installer verifies the SHA-256 manifest and builds in your account. It needs a C compiler, Bash, curl, tar, xz and sha256sum. The optional first-time Whisper build needs CMake and C++. Existing bundled models and runtimes are reused. Reload the extension and the player tab after installing.

- [Setup and browser paths](hex-helper/INSTALL.md)
- [Caption style and playback](hex-helper/README.md#caption-appearance)
- [Cross-platform guide](hex-helper/PORTABLE.md)
- [Stop and resource cleanup](hex-helper/README.md#stopping-captions)
- [Session cancellation tests](hex-helper/tests/test_caption_stop.py)
- [Audio continuity test](hex-helper/tests/playback_qa.py)
- [Appearance and persistence test](hex-helper/tests/appearance_qa.py)
- [AGPL-3.0-only](LICENSE)
