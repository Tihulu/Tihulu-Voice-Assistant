# Hex Helper 0.3 for Pop!_OS

Install for the current user from the Jarvis feature branch. This launcher verifies the files from the pinned commit before running the installer. To upgrade, finish any recording and choose **Engine status → Quit engine** first.

```bash
curl -fsSL https://raw.githubusercontent.com/Tihulu/Tihulu-Voice-Assistant/refs/heads/feat/hex-helper/hex-helper/bootstrap.sh | bash
```

Open **Hex Helper** in Applications. Choose your microphone, folder and format in **Session**, then press **Start recording**. The default destination is `~/Hex-Notlar`. Open **Captions** with Alt+C and minimize the main window to work in other apps. Alt+R opens recent text. If you also want a WAV clip, enable the optional audio buffer before starting and save the clip before stopping.

To try the editor without a recording, choose **Create → Try example → Offline → Generate draft**. Use **Save** for Word, PowerPoint or a reusable draft.

For a session that continues after closing every window, start from the terminal with `~/.local/bin/hex-helper start` and end with `~/.local/bin/hex-helper stop`. Run `~/.local/bin/hex-helper doctor` to check your setup.

See the [user guide](README.md) for Hex prerequisites, privacy details, export, model connections, command-line usage, and OpenCode setup. The helper does not install Hex or a speech model.
