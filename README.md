# simple-raspi-flight-radar

A Raspberry Pi 4B flight radar using internet aircraft data from adsb.fi. We are adapting a working Python/Pygame radar for a compact analog-style display on a Hosyond 3.5-inch, 480×320 touchscreen. The custom display work is still pending.

## Imported working baseline

The application and configuration were copied from `/home/radar/Raspberry-pi-adsb-radar` on `flightpi.local` through a laptop staging folder. The source checkout was based on [jasonmarquette/Raspberry-pi-adsb-radar](https://github.com/jasonmarquette/Raspberry-pi-adsb-radar), commit `15c3d0ac906e6e59e07c6f9cfbbfbc185367c4b7`.

- `radar.py`: unchanged source content from that upstream commit.
- `config.ini`: the actual Pi configuration, including local settings.
- `LICENSE`: original MIT license and Jason Marquette attribution, preserved unchanged.
- `UPSTREAM_README.md` and `images/`: original upstream documentation and image, preserved unchanged. Its example username, paths, service setup, and timing recommendations describe the upstream author's environment, not a confirmed installation on this Pi.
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

Use `python3 radar.py` for fullscreen mode. Press **Esc** or **q** to exit. Run only one instance while testing.

The current application uses a graphical desktop through Pygame. The copied configuration includes SPI/framebuffer fields, but the current script does not read those fields or implement a dedicated SPI output mode. Physical Hosyond display and touch operation still need verification.

## Development workflow

Edit in this laptop's `simple_flight_radar_wifi` folder, commit changes, and push to this private repository. The existing Pi installation is separate; importing these files did not change the Pi's checkout, remotes, running process, or display setup. Deployment from this repository to the Pi is the next setup task.
