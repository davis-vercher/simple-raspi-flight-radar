# Simple internet flight radar — project context

## Read this first

Continue an existing Raspberry Pi project. The Windows project folder now contains the working radar source and configuration imported from the Pi, along with this document. The upstream application was already downloaded and tested directly on the Pi; do not start the project design over.

This document incorporates the project chats **“Plan a simple internet flight radar”** and **“Set up a Raspberry Pi display,”** plus the repository setup and Pi import discussion. The user decided to continue on the laptop instead of moving to the desktop. The user supplied terminal output and copied the Pi checkout to the laptop; Codex inspected that copy. Codex has not reconnected to or rerun the live Pi application during import.

## Goal and scope

- Build a simple flight radar on a **Raspberry Pi 4 Model B** using aircraft data from the **internet over Wi-Fi**.
- No aviation antenna, SDR, or local ADS-B receiver is required for the intended approach.
- The desired appearance is a compact analog radar: black background, green rings, aircraft blips, rotating sweep, fading glow, and short aircraft trails.
- Use a circular radar with a small status area and large, sparse labels suitable for a **480×320 landscape touchscreen**. Callsign/altitude labels were discussed as possibilities, not finalized requirements.
- Keep the interface focused on flight radar. Weather, marine tracking, audio, and other multi-screen features from inspiration projects are outside the requested scope.
- The user envisions a small **Pelican-case-style enclosure**, with the screen roughly the Pi's size. No enclosure has been finalized.
- Ultimately, the end user should be able to take the device to different locations. **User location entry and automatic location detection are explicitly deferred.** Use the fixed radar center below for now.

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

They were run in the **Pi terminal through TigerVNC**, not in the Windows project folder. The user subsequently confirmed the absolute path as `/home/radar/Raspberry-pi-adsb-radar` and the upstream origin as `https://github.com/jasonmarquette/Raspberry-pi-adsb-radar.git`. The source checkout's HEAD was `15c3d0ac906e6e59e07c6f9cfbbfbc185367c4b7`; its local configuration was modified. `radar.py` content matches that commit; the Windows copy reports a file-mode difference because executable permissions were not preserved in transfer.

Pressing **Esc** in the radar window was the documented way to exit. Windowed mode was used for VNC testing.

### Latest working configuration — preserve these values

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
- **Range:** 50 miles in the copied configuration. The earlier user report said 10 miles; preserve the actual imported value unless the user requests a change.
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
- Screen driver setup, touch operation, orientation, and actual animation performance have **not been confirmed working** in the retrieved chats. The last software progress was through VNC while waiting for the screen.
- Adapt the animation to measured screen performance. Keep labels sparse and readable. Measure assembled hardware and cooling/cable clearance before choosing the enclosure.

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
- **Pi:** an upstream checkout exists and runs. Configuration was edited there. No custom radar UI implementation has been recorded yet.
- The custom green sweep, glow, trails, compact status area, and 480×320 layout are planned work, not completed features.
- No Pi source files, screenshots, credentials, or Git history are embedded in this document.
- The Pi is a separate computer. Connecting this laptop folder to GitHub does not transfer the Pi checkout or change its Git remotes.

## Current workflow — laptop and private GitHub repository

The user is **staying on this laptop** and using the private repository as the project's source repository. The previous desktop migration and email transfer plans are superseded.

1. Keep using the current Codex project folder: `C:\Users\Personal\Documents\simple_flight_radar_wifi`. Its local folder name can differ from the GitHub repository name.
2. Edit and review project files locally in Codex.
3. Commit selected changes and push `main` to `origin` to store them on GitHub. Local edits are not uploaded automatically.
4. Use `git pull --ff-only` to bring in remote updates when local work is clean.
5. Continue connecting to the Pi through the laptop's SSH/TigerVNC setup. The source has been imported; deployment from this private repository to the Pi is not yet configured.

This private repository will hold this project's development work. The upstream `jasonmarquette/Raspberry-pi-adsb-radar` repository remains the origin of the application already running on the Pi. Preserve its license and attribution when importing or adapting its code. The deployment workflow between the laptop and Pi has not yet been established.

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

1. Reconnect from the laptop and confirm the existing radar still runs with the latest settings.
2. Establish a deployment/update workflow from this private repository to the Pi, preserving its existing working checkout until the replacement is verified.
3. Adapt the radar to the chosen analog appearance and 480×320 display. Keep the imported settings (50-mile range, one-second polling, Whiting Field center) unless the user requests changes; note the earlier 10-mile preference.
4. When the Hosyond is available, verify its exact driver requirements and test display/touch/performance on the installed OS before changing the working display setup.
5. Defer portable location selection and enclosure finalization until the core display works.

The prior sessions used small, sequential setup steps with the user reporting terminal output or screenshots. Continue with clear instructions that identify whether commands run on Windows or on the Pi.

## Suggested message for a new project chat

> Read PROJECT_HANDOFF.md and README.md. We are developing on this laptop in the local checkout of davis-vercher/simple-raspi-flight-radar. The working source and configuration from my Raspberry Pi 4 have been imported, preserving the upstream MIT license and documentation. Preserve the copied settings: 50-mile range, one-second API polling, and NAS Whiting Field center; an earlier chat said 10 miles, but the actual copied file says 50. We have not written the custom analog radar UI or set up deployment from this repository to the Pi yet. The selected display is the Hosyond 3.5-inch 480×320 touchscreen; location selection is deferred.
