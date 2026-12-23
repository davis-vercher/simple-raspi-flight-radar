# Simple internet flight radar — project context

## Read this first

Continue an existing Raspberry Pi project. The Windows project folder now contains the working radar source and configuration imported from the Pi, along with this document. The upstream application was already downloaded and tested directly on the Pi; do not start the project design over.

This document incorporates the project chats **“Plan a simple internet flight radar”** and **“Set up a Raspberry Pi display,”** plus the repository setup and Pi import discussion. The user decided to continue on the laptop instead of moving to the desktop. The user supplied terminal output and copied the Pi checkout to the laptop; Codex inspected that copy. Codex has not reconnected to or rerun the live Pi application during import.

## Goal and scope

- Build a simple flight radar on a **Raspberry Pi 4 Model B** using aircraft data from the **internet over Wi-Fi**.
- No aviation antenna, SDR, or local ADS-B receiver is required for the intended approach.
- The desired appearance is a compact analog radar: black background, green rings, aircraft blips, rotating sweep, fading glow, and short aircraft trails.
- Use a circular radar with a small status area and readable labels suitable for a **480×320 landscape touchscreen**. Every aircraft blip must have a label. The latest request explicitly permits overlapping labels and calls for simple fixed positions instead of connecting lines and collision avoidance, which caused labels to jump.
- Keep the interface focused on flight radar. Weather, marine tracking, audio, and other multi-screen features from inspiration projects are outside the requested scope.
- The user envisions a small **Pelican-case-style enclosure**, with the screen roughly the Pi's size. No enclosure has been finalized.
- Ultimately, the end user should be able to take the device to different locations. **Manual latitude/longitude and range entry** are now implemented with a touchscreen keypad and confirmed working by the user on the Pi. Automatic location detection remains deferred. The imported configuration below supplies the initial center and range.

## Repository already running on the Pi

**Working foundation:** [jasonmarquette/Raspberry-pi-adsb-radar](https://github.com/jasonmarquette/Raspberry-pi-adsb-radar)

The previous chat selected this as a close fit: a Python/Pygame radar originally built for Pi 4B, using internet aircraft data from adsb.fi. Its MIT license and Jason Marquette attribution are preserved in `LICENSE`. The upstream README is preserved as `UPSTREAM_README.md`.

These commands were provided and followed by the user's report that the radar was working:

```bash
git clone https://github.com/jasonmarquette/Raspberry-pi-adsb-radar.git
cd Raspberry-pi-adsb-radar
nano config.ini
python3 radar.py --windowed
```

They were run in the **Pi terminal through TigerVNC**, not in the Windows project folder. The user subsequently confirmed the absolute path as `/home/radar/Raspberry-pi-adsb-radar` and the upstream origin as `https://github.com/jasonmarquette/Raspberry-pi-adsb-radar.git`. The source checkout's HEAD was `15c3d0ac906e6e59e07c6f9cfbbfbc185367c4b7`; its local configuration was modified. At import, `radar.py` content matched that commit; the Windows copy reported a file-mode difference because executable permissions were not preserved in transfer. The local application has since been modified as described under Current development state.

Pressing **Esc** in the radar window was the documented way to exit. Windowed mode was used for VNC testing.

### Imported working configuration — initial defaults

The actual copied Pi `config.ini`, under `[radar]`, contains:

```ini
[radar]
center_lat = 30.724139
center_lon = -87.021833
range_mi = 50
refresh_seconds = 1
api_poll_seconds = 1
minimum_api_poll_seconds = 1
```

- **Center:** NAS Whiting Field.
- Original user-supplied coordinates: **30°43'26.9"N 87°01'18.6"W**.
- **Range:** 50 miles in the copied configuration. The earlier user report said 10 miles; the actual imported value remains the initial default. Users can now choose their own range in Settings.
- **API refresh:** 1 second in both API fields, verified in the copied file. The screen refresh field is also one second.
- **Latest user report:** “Everything is working.”

Earlier setup instructions used a 50-mile range and 60-second refresh; an intermediate working test used seven seconds. A later user report described 10 miles and one second, but the actual transferred configuration has **50 miles and one second**. The imported file is the source of truth for this baseline; no values were changed during import.

The copied `[display]` section includes `display_type = spi`, `device = /dev/fb0`, and `write_framebuffer = true`. The current script does not read those fields and only supports its Pygame HDMI/desktop output mode. Their presence is not evidence of working SPI or touchscreen support.

The prior chat identified **adsb.fi** as the internet feed. A live response and plotted aircraft were reported during VNC testing. If changing data fetching, inspect the checkout and check current provider documentation rather than relying on historical rate-limit statements. Data polling and sweep animation should be independent so the visual sweep can animate between data updates.

### Other repositories discussed

- [yashmulgaonkar/FlightScnr_Pi](https://github.com/yashmulgaonkar/FlightScnr_Pi): the user's original inspiration. Its larger feature set was more than this project needed. **This is not the repository used for the working Pi test.**
- [dustsignal/adsb-radarscope](https://github.com/dustsignal/adsb-radarscope): considered for its browser-based green CRT appearance; not selected or reported installed.
- [elm1nst3r/DeskFlight](https://github.com/elm1nst3r/DeskFlight): considered as visual inspiration, but targets ESP32 hardware; not selected or reported installed.

An initial custom web-application idea was superseded by evaluating and running the existing Python radar. Do not treat that early idea as the chosen architecture.

## Hardware and display

- **Raspberry Pi 4 Model B**.
- **128 GB microSD card**, power cable/supply, and a microSD adapter for the laptop.
- The user purchased the **Hosyond 3.5-inch 480×320 touchscreen**, [Amazon product B0BJDTL9J3](https://www.amazon.com/dp/B0BJDTL9J3).
- The prior discussion identified this model as a GPIO-mounted SPI display with resistive touch. Confirm the actual board/revision and manufacturer instructions before installing drivers.
- HDMI alternatives were discussed, but the user explicitly chose the Hosyond. Do not substitute a different screen without a new request.
- The user has now attached the screen and confirmed that it displays the Pi desktop and TigerVNC shares that same desktop. Apparent keyboard/input failures were resolved by changing the reported display mode from 0.007 Hz to 30 Hz, verified across reboot. The stylus mapping was subsequently corrected with a vertical touch flip and confirmed working. The original radar's crowded layout was replaced with a compact layout; the user confirmed the compact version works and supplied a screenshot with seven live aircraft. Editable coordinates/range and labels for every blip also work on the Pi. The user then reported labels jumping and long connector lines, and requested fixed labels with collisions allowed. After receiving the simplified version and update instructions, the user replied “Perfect” and requested saving all progress to GitHub.
- Adapt the animation to measured screen performance. Keep labels readable while honoring the requirement to show all of them. Measure assembled hardware and cooling/cable clearance before choosing the enclosure.

### Confirmed physical display setup

- Board label: `3.5inch RPi Display`, `480X320 Pixel`, `XPT2046 Touch Controller`.
- The user's live diagnostics reported Debian 13 Trixie (13.8), kernel `6.18.65+rpt-rpi-v8`, and a Wayland session. No `/dev/fb*` device existed before enabling the overlay.
- `dtoverlay -h piscreen` confirmed the `drm` option, and `modinfo -F filename ili9486` confirmed the kernel's DRM display module was installed.
- The original boot configuration was backed up to `/boot/firmware/config.txt.before-hosyond`.
- These lines were appended to `/boot/firmware/config.txt` and the Pi was rebooted:

```ini
[all]
# Hosyond 3.5-inch SPI display
dtoverlay=piscreen,drm,speed=16000000,rotate=0
```

- The user confirmed the desktop appeared on the physical display and TigerVNC reconnected and mirrored mouse movement. Touch opened the menu in an initial test. The later apparent keyboard failure was resolved with the display-timing correction below. SSH from laptop PowerShell works as `radar@flightpi.local`, providing a separate control path.
- The setup used the installed kernel driver; no `LCD-show` installer, OS reflash, or switch to X11 was needed. This boot configuration is separate from this repository's application `config.ini`.

### Resolved desktop refresh-rate issue

- Package versions reported over SSH: `labwc 0.20.2-1~bpo13+1`, `wayvnc 0.10.2-1+rpt3`.
- Symptoms: mouse movement and menu clicks worked, but typing appeared to show only the first character on both the physical screen and VNC. The on-screen keyboard also appeared unresponsive. This began before the radar was launched.
- Restarting the viewer/server and stopping Squeekboard did not provide reliable typing. F8/Fn+F8 did not open the viewer menu. The proposed permanent on-screen-keyboard disable/reboot steps were paused; their execution was not confirmed.
- `wlr-randr` showed output `SPI-1`, 480×320, **0.007000 Hz (preferred, current)**. This matches a [reported ILI9486 driver timing issue](https://www.mail-archive.com/dri-devel@lists.freedesktop.org/msg590304.html) that can prevent application redraws.
- From the laptop SSH session, this temporary command corrected the reported timing:

```bash
XDG_RUNTIME_DIR="/run/user/$(id -u)" wlr-randr --output SPI-1 --custom-mode 480x320@30Hz
```

- The user confirmed normal typing afterward and verified that `wlr-randr` reported **30 Hz as the current mode**. The advertised timing fixes desktop scheduling; it does not guarantee 30 physical frames per second over SPI.
- During diagnosis, `pkill -TERM -x squeekboard` temporarily closed the on-screen keyboard. This was not the successful fix; it may need restarting/retesting.
- The server log also contained a PAM setuid warning, capture-buffer-format errors, and a shader-cache warning for `/nonexistent`. No authentication or renderer settings were changed to solve the typing symptom.

### Persistent timing correction — verified after reboot

The user saved this line in `~/.config/labwc/autostart`, preserving the existing contents:

```bash
wlr-randr --output SPI-1 --custom-mode 480x320@30Hz &
```

After rebooting, the user confirmed VNC typing worked and `wlr-randr` reported `480x320 px, 30.000000 Hz (current)`. The on-screen keyboard also reappeared. The timing correction is now verified across reboot; it is not necessary to disable the on-screen keyboard to restore VNC typing. A separate stylus coordinate mismatch was then corrected as described below.

The running compositor was `/usr/bin/labwc -m`, so user configuration augments system configuration. Desktop startup already supplies the Wayland environment; the SSH-only `XDG_RUNTIME_DIR` prefix is not needed in the autostart file. Preserve both this startup line and the boot overlay's working rotation/SPI speed when continuing application development.

### Touch orientation correction — verified

- After the refresh fix, the user reported that tapping the top-right keyboard icon activated the on-screen keyboard's Enter key instead.
- Diagnostics identified `ADS7846 Touchscreen` at `/dev/input/event4`; `/usr/bin/libinput` is installed. Match the device by name when configuring it, because event numbers may change.
- The user ran `sudo libinput debug-events --device /dev/input/event4 --grab` and tapped top-left, top-right, bottom-right, bottom-left in that order. Initial normalized coordinates (percent) were approximately `(6.88, 93.46)`, `(95.90, 92.87)`, `(95.14, 5.62)`, `(7.15, 6.37)`.
- These readings show correct horizontal orientation and reversed vertical orientation. They are not precise crosshair measurements, so do not treat their extrema as a final calibration of the panel's edges.
- Verified correction: libinput calibration matrix `1 0 0 0 -1 1`, which maps `(x, y)` to `(x, 1-y)` after the existing kernel touch transforms. The rule is saved at `setup/99-hosyond-touch.rules` and was installed as `/etc/udev/rules.d/99-hosyond-touch.rules` on the Pi.
- After installation and reboot instructions, the user retested the stylus and confirmed it was working. No additional scale/offset correction was applied. Preserve this device-specific rule, the working display overlay, and the 30 Hz autostart line when deploying or changing the application.

## Pi operating system and access already set up

- An old 2021 OS image was replaced with a fresh **Raspberry Pi OS 64-bit with desktop** using Raspberry Pi Imager.
- The previous chat interpreted the reported system output as **Debian 13 “Trixie,” `aarch64`**.
- Hostname: **`flightpi`**, reached as **`flightpi.local`**.
- Username: **`radar`**.
- The Pi is on the user's home network.
- SSH from the Windows laptop worked:

```powershell
ssh radar@flightpi.local
```

- VNC was enabled through `sudo raspi-config` → Interface Options → VNC.
- **TigerVNC Viewer** on Windows successfully displayed and controlled the Pi desktop. Connect to `flightpi.local` using the Pi account.
- The password was chosen in Imager and is not recorded here. Do not request that it be placed into this document.
- Closing the VNC viewer leaves the Pi running. Shut down the Pi through its desktop or OS before disconnecting power.

The following package installation was instructed; the user reported that package updates finished before launching the working radar:

```bash
sudo apt update
sudo apt install -y sudo git python3-pygame python3-requests python3-pil
```

Do not reflash or reinstall the Pi as a routine next step. It already has a working baseline.

## Current development state

- **Windows laptop folder:** `C:\Users\Personal\Documents\simple_flight_radar_wifi`.
- This folder is now the local Git checkout of the user's private repository, [davis-vercher/simple-raspi-flight-radar](https://github.com/davis-vercher/simple-raspi-flight-radar).
- Remote `origin`: `https://github.com/davis-vercher/simple-raspi-flight-radar.git`.
- Local branch `main` tracks `origin/main`. The working Pi source, actual configuration, original license, `.gitignore`, upstream README, and image have now been imported into this repository.
- The transfer copy remains at `C:\Users\Personal\Documents\flight-radar-pi-import`. Its `.git` directory was not imported; this project's existing Git history and `origin` remain separate.
- **Pi:** the original upstream script remains available. The user confirmed both the compact version (`radar-compact.py`) and the subsequent settings version (`radar-settings.py`) work on the Pi. The compact screenshot showed live traffic, seven plotted aircraft, and the 50-mile range. The user confirmed every aircraft now has a label, then requested simpler fixed positions because the collision-avoidance system caused labels to jump and connectors to stretch.
- **Laptop implementation:** `radar.py` automatically uses a compact 480×320 composition on screens narrower than 800 pixels or shorter than 480 pixels. It draws a black/green scope, compass markers, aircraft blips/heading ticks, and a fixed compact status panel. Every plotted aircraft receives a callsign/altitude label. Compact labels use a fixed offset above/right of the blip, clamped to the scope display area at the edges. No collision avoidance, label backgrounds, or label connector lines remain. Labels may overlap, and blips are redrawn above text. Drawing order uses callsigns rather than changing distance priority. The large-screen renderer also has no label cap or alternating offsets based on aircraft list position.
- The panel shows aircraft count, range, feed status, data age, center latitude/longitude, and a large Settings button. It omits the large sidebar's IP address, aircraft types, kilometer readout, and timing footer to make room for the coordinates and button.
- **Location/range editor:** tap Settings or press **s**; tapping the range or center readout opens that field directly. A built-in numeric keypad and physical/VNC keyboard support decimal degrees and a range in statute miles. Latitude is limited to -90..90, longitude to -180..180, and range to 0.1..250 miles. Negative latitude means south; negative longitude means west. Save validates, atomically updates the three options in the adjacent `config.ini`, and applies them without a restart. Other options are preserved. Cancel/Esc discards edits; validation or save errors leave the form open. The full coordinate precision is retained in the editor/config even though the compact sidebar shows five decimal places.
- A single background request worker keeps Settings and exit controls responsive during network requests. Context-tagged caches and captured request coordinates prevent old-location data from reappearing after a change. Existing poll intervals and retry/backoff delays remain in force, including across a settings change. API query radii are now converted from statute miles to nautical miles and rounded up; rendering filters to the exact configured statute-mile radius.
- `--windowed` now defaults to 480×320; `--size WIDTHxHEIGHT` selects a preview/window size. `--preview PNG` writes simulated traffic offline, marked DEMO, without Pygame or Requests being needed. Pillow is required for previews; live operation still needs all original dependencies.
- Initial compact-layout checks exercised 20 render cases across four sizes, including dense/empty/cached traffic, text bounds and collision avoidance, plus switching between large and compact layouts and rejecting invalid preview sizes. Collision avoidance was subsequently removed at the user's request. The settings form also passed bounds/collision checks at four sizes including validation/save-error messages. Fifteen automated tests in `tests/test_settings.py` passed using actual Pygame events with a dummy display and mocked network responses: persistence, invalid values, atomic save failure, Cancel, touch/keypad/VNC-style keyboard entry, context-matched cache/requests, API radius conversion, preserved retry delays, and responsive input while a fetch is pending. These do not verify the physical touchscreen.
- Settings and fixed labels for every aircraft are confirmed working by the user on the Pi. The fixed-label simplification passed offline checks for all aircraft labeled and text inside the image across 20 compact cases at four sizes (including 20/100 clustered targets), plus 20 labeled aircraft on the large-screen layout. Additional checks confirm label positions remain unchanged when other aircraft are added, removed, or reordered, and no label connector lines are drawn. The laptop `config.ini` remains unchanged. Settings saved on the Pi may differ from the laptop baseline; preserve the Pi copy when updating the script. Animated sweep/glow and aircraft trails remain planned work.
- This milestone includes the layout/settings changes, automated tests, display setup notes, and touchscreen rule. Check Git status and the commit log for publication/synchronization state.
- **Stylus quit control — confirmed on Pi:** a 44×32-pixel **X** at the top left of the native 480×320 radar and Settings screens, scaled with the window. Mouse/stylus activation uses the same cleanup path as keyboard exit. X in Settings quits the application and discards unsaved edits; Cancel/Esc still returns to the radar. Local checks verified quitting both screens at three sizes, draft discard, worker/display cleanup, and text bounds with the new button. Existing 15 automated tests still pass. The user subsequently reported “Everything works” after the Pi update and requested publishing to GitHub.
- **Desktop launcher — confirmed on Pi:** `python3 radar-settings.py --install-launcher`, run once on the Pi, generates a green radar PNG icon, `Flight Radar.desktop` in the user's desktop folder, and `flight-radar.desktop` in the user's application directory. It detects the desktop folder via `xdg-user-dir DESKTOP` with `~/Desktop` fallback, honors `XDG_DATA_HOME`, stores absolute script/interpreter paths, and launches fullscreen without a terminal. It requires no sudo or extra packages, does not change the application configuration, and does not enable boot autostart. If a file-manager launch prompt appears, choose Execute. Rerun installation if the script or interpreter moves. Installer generation/reinstallation passed local checks using temporary directories and mocked Linux/desktop detection; the user also confirmed it works on the real Pi.
- The earlier milestone was committed and pushed as `4b38322` (compact touchscreen radar, persistent settings, fixed labels, touchscreen rule, tests, notes). The next milestone includes the working desktop launcher/X button and README screenshots. Check the commit log and Git status for the current publication state.
- **README screenshots:** `images/screenshots/radar-demo.png` and `images/screenshots/settings.png` are 480×320 captures of the current application through a local headless Pygame display. The radar uses simulated aircraft and is visibly marked DEMO; these are not photographs or screenshots captured from the physical Pi. The original upstream `images/pi-screen.jpeg` remains unchanged.
- No Pi source files, screenshots, credentials, or Git history are embedded in this document.
- The Pi is a separate computer. Connecting this laptop folder to GitHub does not transfer the Pi checkout or change its Git remotes.

## Current workflow — laptop and private GitHub repository

The user is **staying on this laptop** and using the private repository as the project's source repository. The previous desktop migration and email transfer plans are superseded.

1. Keep using the current Codex project folder: `C:\Users\Personal\Documents\simple_flight_radar_wifi`. Its local folder name can differ from the GitHub repository name.
2. Edit and review project files locally in Codex.
3. Commit selected changes and push `main` to `origin` to store them on GitHub. Local edits are not uploaded automatically.
4. Use `git pull --ff-only` to bring in remote updates when local work is clean.
5. Continue connecting to the Pi through the laptop's SSH/TigerVNC setup. The source has been imported; application updates currently use SCP to a separate script filename. A regular deployment from the private Git repository is not yet configured.

This private repository will hold this project's development work. The upstream `jasonmarquette/Raspberry-pi-adsb-radar` repository remains the Pi checkout's Git origin. Preserve its license and attribution when adapting its code. Current transfers use SCP; a regular Git-based deployment workflow is still to be established.

## First checks on the existing Pi

The user already supplied `pwd`, `git remote -v`, `git rev-parse HEAD`, `git status --short`, and `ls -la` output before copying the checkout. These read-only checks remain useful before any future deployment. Run them **in a Pi terminal**, after connecting:

```bash
cd ~/Raspberry-pi-adsb-radar
pwd
git remote -v
git branch --show-current
git rev-parse HEAD
git status --short
git diff -- config.ini
cat config.ini
```

Inspect output locally and omit any secrets before sharing it. Preserve existing configuration changes before pulling updates, replacing files, or changing branches.

## Next work

1. Keep the current Pi build as the verified baseline: compact radar, editable center/range, fixed aircraft labels, desktop launcher, and top-left stylus X. The user confirmed everything works. No additional setup or packages are needed for this milestone.
2. Continue using SCP for application updates as documented in README.md, preserving Pi-local `config.ini`, `radar-compact.py`, the original `radar.py`, and the working display/touch setup. A regular Git-based deployment workflow can be established later; the Pi checkout's Git origin still points to the upstream repository.
3. Refine from real-device feedback, then add the planned analog sweep/glow and trails. The imported defaults remain 50 miles, one-second polling, and Whiting Field; end users can now deliberately change center/range through Settings.
4. Measure radar rendering/animation performance on the Hosyond display. Preserve the verified display timing and touch mapping while adapting the interface.
5. Keep automatic location detection and enclosure finalization deferred. Manual location selection is implemented and confirmed working on the Pi.

The prior sessions used small, sequential setup steps with the user reporting terminal output or screenshots. Continue with clear instructions that identify whether commands run on Windows or on the Pi.

## Suggested message for a new project chat

> Read PROJECT_HANDOFF.md and README.md. We are developing on this laptop in the local checkout of davis-vercher/simple-raspi-flight-radar. The Pi's Hosyond 480×320 display works, with the 30 Hz desktop timing correction and vertical touch flip verified. The user confirmed the compact radar, editable center/range Settings, fixed labels for every aircraft, desktop launcher, and top-left stylus X work on the Pi. Labels intentionally overlap; no collision avoidance or label connectors should be restored without a new request. --install-launcher creates the Flight Radar desktop icon; rerun only if needed, such as after moving the script. README includes current 480×320 radar/Settings captures; the radar image uses simulated DEMO traffic. Preserve the upstream license, working display/touch settings, and Pi-local config.ini. Initial settings were 50 miles, one-second API polling, and NAS Whiting Field; user edits should persist. Sweep animation/trails and automatic location detection remain future work. Check Git status and the commit log for publication state.
