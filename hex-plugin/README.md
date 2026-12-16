# Hex Helper 0.9.2

A standalone build of the caption extension and its local Rust companion. This directory has its own installer, source, tests and license. Use this folder for the 0.9.2 version.

## Linux x86_64 · Tek komutla kurulum

```bash
curl -fsSL https://raw.githubusercontent.com/Tihulu/Tihulu-Voice-Assistant/hex-helper-0.9.2/hex-plugin/install.sh | bash
```

Önce açık kaydı bitir, altyazıları kaydet ve durdur. Betik kodu doğrular ve kullanıcı hesabında derler. Sistem paketlerini değiştirmez. Bash, curl, tar, xz, sha256sum ve C derleyicisi gerekir. Mevcut ses modeli korunur. CMake ve C++ varsa ilk kurulumda Whisper ve küçük bir model de hazırlanır. Kurulumdan sonra `brave://extensions` üzerinden Hex Helper’ı yeniden yükle ve video sekmesini yenile. İlk kurulumda geliştirici modunu açıp paketlenmemiş eklenti klasörünü seç.

**Aa Görünüm** ile yazı tipini, puntoyu, kalınlığı, gölgeyi veya konturu, renkleri, yazı ve arka plan opaklığını ve videodaki konumu ayarla. Masaüstünde **Aa · Altyazı görünümü** veya yüzen pencerede **Aa** düğmesini kullan. Kısa ağ kesintilerinde daha fazla tampon için **10 sn** seçeneğini dene.

## İngilizce altyazıda GPU kurulumu

Eski sürümde **CPU · GPU unavailable · Auto · runtime failed** gördüysen önce altyazıları durdur, kayıtlarını kaydet ve şu komutu çalıştır.

```bash
curl -fsSL https://raw.githubusercontent.com/Tihulu/Tihulu-Voice-Assistant/hex-helper-0.9.2/hex-plugin/install.sh | HEX_HELPER_BUILD_GPU=1 bash
```

Betik kurulu modelleri korur ve yerel motoru Türkçe → İngilizce ayarlarıyla dener. Çalışan GPU motoru varsa derlemeyi atlar. Gerekirse uyumlu CUDA araçlarını, ardından Vulkan'ı dener. Derleme için Make ve C++ gerekir. CMake yoksa doğrulanmış geçici bir kopyasını kullanır. Ekran kartı sürücüsünü değiştirmez. Bu işlem birkaç dakika sürebilir.

Son kontrolde **PASS** ile birlikte **GPU · CUDA** veya **GPU · Vulkan** görmen gerekir. Brave'de eklentiyi yeniden yükle, video sayfasını yenile ve sürümün **0.9.2** olduğunu kontrol et. Sonra **AI Market → GPU ve motor → EN dene** ile aynı testi tekrarlayabilirsin. Terminalden `~/.local/bin/hex-helper gpu-check --english` komutu da çalışır. Test üç saniyelik yapay bir sinyal kullanır. Mikrofonu açmaz ve çeviri doğruluğunu ölçmez.

## Gecikmeli oynatmada ses

0.9.2, Chromium tabanlı tarayıcılarda 6, 10 ve 16 saniyelik oynatma sırasında duyulabilen düzenli tıklamaları giderir. Oynatıcı, kendi kaydettiği Opus paketlerini ses örneği sayısına göre art arda yerleştirir ve görüntü karelerini aynı zaman çizelgesine uyarlar. Güncellemeden sonra eklentide **0.9.2** yazdığını kontrol et. Gecikme ayarını değiştirmen gerekmez.

## Türkçe videoda yalnız İngilizce altyazı

Hedef dillerin yanındaki **EN** düğmesini seç. Üstteki EN / TR düğmeleri panel dilini değiştirir. Konuşma dili için **Türkçe**, çeviri için **Whisper → İngilizce** ve oynatma için **10 sn** ile başla. Çok dilli Whisper doğrudan İngilizce üretir. İki dili birlikte görmek istediğinde **Özgün metni de göster** seçeneğini aç. Önceki sürümden geçişte bu seçenek bir kez kapatılır.

**AI · Senk.** panelindeki **Rahat** seçeneği uzun cümlelere daha fazla okuma süresi tanır. Ses önce geliyorsa kaydırıcıyı **Daha erken** yönüne al. Gecikmeli oynatmada ±3 saniye ayar yapılabilir. Canlı tanımada sonuç gelmeden altyazı gösterilemez. Oynatıcının hazır altyazıları kendi zamanlarını izler.

## AI Market ve GPU

Masaüstü Hex Helper içinde **AI Market** ekranından kurulu konuşma ve çeviri modellerini kontrol et. Media Center isteğe bağlıdır. Hex Helper, uyumlu modelleri mevcut yerinden kullanır. Farklı bir klasör için motoru başlatırken `HEX_HELPER_MODELS` değişkenine mutlak yolu ver. **Model ekle** ile Whisper veya Argos dil çiftlerini seçebilirsin. Bağımsız Argos, Python ortamını ilk etkinleştirmede hazırlar ve CPU’da çalışır.

**GPU ve motor** ekranında önce donanımı ve motorları kontrol et, ardından **GPU’yu dene** ile seçili konuşma modelini test et. Linux x86_64 üzerinde **Derle** seçeneği kurulu CUDA araçlarını ve ardından Vulkan’ı dener. Sürücü kurulumu yapmaz. **Sadece GPU** modunda doğrulanamayan hızlandırma hata olarak görünür. **Otomatik** modda işlemciye geçilebilir.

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
- [Opus timing tests](hex-helper/tests/audio_clock.test.cjs)
- [Audio continuity test](hex-helper/tests/playback_qa.py)
- [Appearance and persistence test](hex-helper/tests/appearance_qa.py)
- [AGPL-3.0-only](LICENSE)
