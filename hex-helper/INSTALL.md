# Hex Helper for Pop!_OS

Install for the current user from the Jarvis feature branch. This launcher verifies the files from the pinned commit before running the installer.

```bash
curl -fsSL https://raw.githubusercontent.com/Tihulu/Tihulu-Voice-Assistant/feat/hex-helper/hex-helper/bootstrap.sh | bash
```

Open **Hex Helper** in Applications. Select a folder and format in **Session**, then press **Start recording**. To monitor while working, keep the window open or minimize it. To continue after closing the window, start from the terminal with `~/.local/bin/hex-helper start` and end with `~/.local/bin/hex-helper stop`.

See the [user guide](README.md) for Hex prerequisites, privacy details, export, model connections, command-line usage, and OpenCode setup. The helper does not install Hex or a speech model.
