# simple-raspi-flight-radar

A Raspberry Pi 4B flight radar using internet aircraft data from adsb.fi. The user has confirmed the compact green radar layout, editable center/range settings, fixed labels for every aircraft, desktop launcher, and stylus-operated X button work on the Hosyond 3.5-inch, 480×320 touchscreen. Labels may overlap, as requested, and stay beside their own blips without connector lines or collision avoidance.

This was created as a Christmas gift for my brother - a Naval pilot.

## App screenshots

Captures of the current application interface at the display's native **480×320** resolution. These were captured locally; the radar view uses simulated traffic, marked **DEMO**. Live operation uses aircraft data from adsb.fi.

### Radar

![Flight Radar showing aircraft labels, center coordinates, range, Settings, and the top-left X button](images/screenshots/radar-demo.png)

### Location and range settings

![Settings screen with latitude, longitude, range in miles, a numeric keypad, Save, Cancel, and the X button](images/screenshots/settings.png)

## Imported working baseline

The application and configuration were copied from `/home/radar/Raspberry-pi-adsb-radar` on `flightpi.local` through a laptop staging folder. The source checkout was based on [jasonmarquette/Raspberry-pi-adsb-radar](https://github.com/jasonmarquette/Raspberry-pi-adsb-radar), commit `15c3d0ac906e6e59e07c6f9cfbbfbc185367c4b7`.

- `radar.py`: imported from that upstream commit, then adapted with a compact layout, offline previews, and touchscreen settings. A single background feed worker keeps input responsive while retaining the configured polling interval and error backoff.
- `config.ini`: the configuration imported from the Pi. Saving settings on the Pi changes its local copy; the laptop copy remains the imported baseline until copied back deliberately.
- `LICENSE`: original MIT license and Jason Marquette attribution, preserved unchanged.
- `UPSTREAM_README.md` and `images/pi-screen.jpeg`: original upstream documentation and image, preserved unchanged. Its example username, paths, service setup, and timing recommendations describe the upstream author's environment, not a confirmed installation on this Pi.
- `images/screenshots/`: captures of the current application used in this README.
- `PROJECT_HANDOFF.md`: project decisions, hardware, access details, and remaining work.

The imported configuration centers on NAS Whiting Field (`30.724139`, `-87.021833`), uses a **50-mile range**, and requests aircraft updates every **one second**. An earlier chat described a 10-mile range; the import preserves the actual copied file's 50-mile setting. No configuration values were changed during import.

## Run on the Pi

From the Pi's graphical desktop, install the system dependencies if they are missing:

```bash
sudo apt update
sudo apt install -y git python3-pygame python3-requests python3-pil
```

In a directory containing this repository's `radar.py` and `config.ini`:

```bash
python3 radar.py --windowed
```

Use `python3 radar.py` for fullscreen mode. Tap the **X at the top left** to quit from the radar or Settings screen. Press **Esc** or **q** to exit the radar, or **s** to open Settings. Run only one instance while testing.

`--windowed` now starts at 480×320. Use `--windowed --size 1280x720` to test a larger window.

## Desktop launcher

The user has confirmed the desktop launcher and X button work on the Pi. To install the launcher after copying the application to a new Pi, run this once in the **Pi desktop terminal**:

```bash
cd ~/Raspberry-pi-adsb-radar
python3 radar-settings.py --install-launcher
```

This creates a green **Flight Radar** desktop icon and an application-menu entry for the current user. Double-click or double-tap the desktop icon to open fullscreen, then tap **X** to return to the desktop. If a launch prompt appears, choose **Execute**. No `sudo` or additional packages are needed.

The installer discovers the desktop folder using `xdg-user-dir DESKTOP`, falling back to `~/Desktop`. It writes `Flight Radar.desktop` there and installs an application entry and PNG icon under `~/.local/share` (or `XDG_DATA_HOME` if set). The [desktop entry](https://specifications.freedesktop.org/desktop-entry/latest/recognized-keys.html) records the absolute paths of the running script and its Python interpreter, with `Terminal=false`; it does not change `config.ini` or start the radar automatically at boot. Run the command again if the script or interpreter moves. In a fresh clone where the application is named `radar.py`, use `python3 radar.py --install-launcher` instead.

## Compact layout and offline preview

Screens narrower than 800 pixels or shorter than 480 pixels use the compact layout, composed for 480×320 and centered proportionally in other small windows. Larger displays retain the original layout.

- Black/green scope, range rings, compass markers, aircraft blips, and heading ticks.
- All valid aircraft within the configured range stay plotted and receive a callsign/altitude label. Compact labels use a fixed offset above and to the right of their blips, clamped inside the scope's display area at the edges. Labels may overlap; there are no connector lines or adjustments based on nearby traffic. Blips remain visible above text. The large-screen layout also labels every aircraft.
- A status panel shows aircraft count, range, live/cached/waiting feed state, data age, and the radar center's latitude/longitude.
- A large **SETTINGS** button opens location and range entry. Tapping the range or coordinates opens the corresponding field directly. The top-left **X** closes the application using the stylus or mouse.
- The compact layout omits the large display's IP address, aircraft-type labels, kilometer readout, and timing footer to leave room for coordinates and Settings.

To render a preview on the Pi without a graphical session or API request:

```bash
python3 radar.py --preview /tmp/radar-preview.png --size 480x320
```

Preview mode needs Pillow and clearly marks the traffic as simulated. Live operation still needs Requests and Pygame. Animated sweep/glow and trails remain future work.

## Edit the center and range

Open **SETTINGS**, tap a field, and enter a value using the built-in numeric keypad or a physical/VNC keyboard. The first digit replaces a selected field's value. **NEXT** advances to the next field; **CLR** clears it; **DEL** removes a digit; **+/-** changes its sign.

- Latitude: decimal degrees from **-90 to 90**; negative means south.
- Longitude: decimal degrees from **-180 to 180**; negative means west.
- Range: **0.1 to 250 miles**, measured from the center to the outer ring.

**SAVE** validates and saves these three values to the `config.ini` beside the running script, preserves other configuration options, and applies them without restarting. Invalid values or a save failure keep the form open with a message. **CANCEL** or **Esc** returns without applying edits; **X** quits the entire application and discards unsaved edits. Keyboard shortcuts include Tab/Shift+Tab, Ctrl+A, Backspace/Delete, and Enter to advance or save the last field.

Changing the center or range clears the previous targets. Cached data and in-flight responses are used only for their matching center/range. Changes do not bypass the normal polling interval or a provider retry delay. The application converts miles to the [API's nautical-mile search radius](https://github.com/adsbfi/opendata), then filters plotted targets to the exact range selected by the user.

The compact version and its settings update are already working on the Pi as `radar-compact.py` and `radar-settings.py`. To copy a future application update to `radar-settings.py`, close the running radar with Esc and run this in **Windows PowerShell outside SSH**:

```powershell
scp "C:\Users\Personal\Documents\simple_flight_radar_wifi\radar.py" radar@flightpi.local:/home/radar/Raspberry-pi-adsb-radar/radar-settings.py
```

Then run this in the **Pi desktop terminal through TigerVNC**:

```bash
cd ~/Raspberry-pi-adsb-radar
python3 radar-settings.py
```

This transfers only the application, preserving the Pi's `config.ini` and working `radar-compact.py`. Settings saved in the new version also affect that older script on its next launch because they share the same configuration file. No additional Pi packages are needed for this update.

## Physical display setup

The current application uses a graphical desktop through Pygame. The copied configuration includes SPI/framebuffer fields, but the current script does not read those fields or implement a dedicated SPI output mode.

The Hosyond now displays the Pi desktop through the installed kernel driver on Trixie/Wayland. Its driver initially reported a 0.007 Hz refresh rate, making typing appear unresponsive. Applying `wlr-randr --output SPI-1 --custom-mode 480x320@30Hz` restored normal typing. That command is now in desktop autostart: after reboot, the user confirmed VNC typing works and the current mode remains 30 Hz. The boot configuration, SSH command, and desktop autostart instructions are recorded in `PROJECT_HANDOFF.md`. The actual physical frame rate remains limited by SPI throughput.

The touchscreen's vertical coordinate was reversed. The device-specific rule in `setup/99-hosyond-touch.rules` was installed as `/etc/udev/rules.d/99-hosyond-touch.rules` on the Pi; after reboot, the user confirmed stylus mapping works correctly. Keep this rule and the display timing configuration when deploying future application updates.

## Development workflow

Edit in this laptop's `simple_flight_radar_wifi` folder, commit changes, and push to this private repository. The existing Pi installation is separate; its Git remote still points to upstream. Application updates are currently copied with SCP as described above. Keep the Pi's user-edited configuration when updating application code.

For local checks in a Python environment with Pillow, Pygame, and Requests installed:

```powershell
python -m unittest discover -s tests -v
```

The tests use a dummy display and mocked network responses. They check settings persistence and validation, touch/keyboard input, cancellation, error handling, matching cached/in-flight data to the selected location, retry delays, and input responsiveness during a pending request. They do not replace a test on the physical Pi touchscreen.
