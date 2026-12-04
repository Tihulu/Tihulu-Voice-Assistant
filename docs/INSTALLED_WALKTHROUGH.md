# Installed walkthrough gate

This gate answers one question the owner cannot answer from a green CI run: does
the Debian package that was built actually install, launch and reach a usable
native state on a real machine? It is a **gate**, not a result. Running it here
records the package's own integrity; it does not install anything on this host
and it does not claim any installed outcome.

## What the gate checks

`tools/installed_walkthrough.py` runs read-only checks against a package file:

1. Package digest equals the accepted build SHA-256.
2. The package contains every shipped member (launcher, desktop entry, icon,
   packaged launcher module and the Python modules).
3. Debian control metadata names `tihulu-jarvis` with its version and architecture.
4. A fresh extraction into a disposable directory that the gate owns and removes.
5. The installed launcher is present, executable and is the native `/bin/sh`
   wrapper rather than a relocated build-machine script.
6. `--check-runtime` answers through the installed launcher: a GTK display is
   reachable and the packaged SVG chart texture renders at 640×320.
7. The installed Python modules are present below the package prefix.
8. Desktop integration metadata carries Name, Exec, Type and Categories.
9. Installation stages no systemd unit, autostart entry or firewall rule.

Every check is recorded as PASS / FAIL / UNKNOWN with its reason. A missing or
unavailable answer is UNKNOWN, never a silent pass, and the summary reports the
counts per outcome.

## Running it

```sh
# Check a freshly built package (extracts to a disposable directory it removes):
/usr/bin/python3 -I -B tools/installed_walkthrough.py \
    --package .release-work/tihulu-jarvis.deb \
    --record walkthrough-record.json

# Check an already extracted prefix as-is:
/usr/bin/python3 -I -B tools/installed_walkthrough.py \
    --package .release-work/tihulu-jarvis.deb \
    --prefix .release-work/preview-root
```

The accepted build's SHA-256 and source head are constants in the gate. When a
later build is accepted, override them without editing the file:

```sh
JARVIS_WALKTHROUGH_DEB_SHA256=<accepted> \
JARVIS_WALKTHROUGH_SOURCE_HEAD=<accepted> \
/usr/bin/python3 -I -B tools/installed_walkthrough.py --package NEW.deb
```

## The owner's ten steps after a real install

The gate covers the package. The following are physical/desktop acceptance and
remain open until an owner performs them on the intended COSMIC desktop with
operator-chosen models. Record PASS / FAIL / UNKNOWN per step with the exact
package SHA-256.

1. Install the package and launch Jarvis. Confirm correct sizing, keyboard focus,
   scrolling and model selection; startup must leave the microphone idle.
2. Run this gate against the installed package. It must end PASS.
3. Authorize one local folder from Files & Research and confirm the listing.
4. Select a FITS file, authorize and run one measurement, and read the result in
   Chat & Voice.
5. Specify an orbit simulation with the required parameters, approve it, and let
   it finish; confirm the saved artifact and its recorded job/artifact IDs.
6. Reopen the saved result by its SHA-256, compare the two saved results at the
   requested time, and read the replay explanation with the separation value.
7. Type "Explain the selected orbit sample" and press Return; confirm the two
   requested lines are fully visible without scrolling.
8. With the answer still on screen, type a single character into the message
   field and confirm it is visible without scrolling.
9. Type "Draft Methods for the selected saved simulation" and press Return;
   confirm Paper Studio opens with the editable source, a read-only diff, and an
   unchanged manuscript.
10. Close the window and confirm nothing from the conversation remains running.

Record the outcome per step. Any UNKNOWN is reported as UNKNOWN, not assumed.

## Honest limits

A PASS from this gate means the accepted artefact is intact, extracts, launches,
reaches a native display and renders its chart, and stages no privileged path.
It does not prove desktop integration on COSMIC or Wayland, physical microphone
or speaker behaviour, model inference quality, or the ten owner steps above.