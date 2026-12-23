#!/usr/bin/env python3

import argparse
import configparser
import json
import math
import os
import socket
import stat
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw, ImageFont


# ============================================================
# Plane Radar Pi - desktop output
# Compact SPI-screen layout plus the original large-display status panel
# ============================================================

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.ini")
MIN_RANGE_MI = 0.1
MAX_RANGE_MI = 250.0
MILES_PER_NAUTICAL_MILE = 1.1507794480235425


class SettingsValidationError(ValueError):
    def __init__(self, message, field):
        super().__init__(message)
        self.field = field


def validate_radar_settings(latitude, longitude, radius):
    fields = (
        (latitude, -90, 90, "Latitude", "-90 to 90"),
        (longitude, -180, 180, "Longitude", "-180 to 180"),
        (radius, MIN_RANGE_MI, MAX_RANGE_MI, "Range", "0.1 to 250 miles"),
    )
    values = []
    for index, (raw, lower, upper, name, limits) in enumerate(fields):
        try:
            value = float(raw)
        except (TypeError, ValueError, OverflowError):
            raise SettingsValidationError(f"Enter a number for {name.lower()}.", index) from None
        if not math.isfinite(value) or not lower <= value <= upper:
            raise SettingsValidationError(f"{name} must be {limits}.", index)
        values.append(value)
    return tuple(values)


def parse_size(value):
    try:
        width, height = (int(part) for part in value.lower().split("x"))
    except (ValueError, TypeError):
        raise argparse.ArgumentTypeError("Use WIDTHxHEIGHT, for example 480x320") from None
    if width < 320 or height < 240:
        raise argparse.ArgumentTypeError("The minimum size is 320x240")
    return width, height


def parse_args():
    parser = argparse.ArgumentParser(description="Plane Radar Pi desktop display")
    parser.add_argument(
        "--display",
        choices=["hdmi"],
        default="hdmi",
        help="Desktop/Pygame output, including the configured SPI screen.",
    )
    parser.add_argument(
        "--windowed",
        action="store_true",
        help="Use a normal resizable window instead of fullscreen.",
    )
    parser.add_argument(
        "--size", type=parse_size, metavar="WIDTHxHEIGHT",
        help="Window or offline preview size (default: 480x320).",
    )
    parser.add_argument(
        "--preview", metavar="PNG",
        help="Save an offline preview with simulated aircraft, then exit.",
    )
    parser.add_argument(
        "--install-launcher", action="store_true",
        help="Create a Flight Radar desktop icon and application-menu entry on the Pi, then exit.",
    )
    args = parser.parse_args()
    if args.size and not (args.windowed or args.preview):
        parser.error("--size requires --windowed or --preview")
    return args


def load_config():
    config = configparser.ConfigParser()

    config["radar"] = {
        "center_lat": "30.14705507846894",
        "center_lon": "-95.39204791784302",
        "range_mi": "10",
        "refresh_seconds": "1",
        "api_poll_seconds": "60",
        "minimum_api_poll_seconds": "15",
        "max_backoff_seconds": "300",
        "cache_file": "/tmp/plane-radar-aircraft-cache.json",
    }

    config["display"] = {
        "save_preview": "false",
        "preview_file": "/tmp/plane-radar-preview.png",
        "show_heading_lines": "true",
        "heading_line_length": "26",
        "heading_line_gap": "7",
        "heading_line_width": "2",
    }

    config.read(CONFIG_PATH)

    radar_config = config["radar"]
    display_config = config["display"]
    latitude, longitude, radius = validate_radar_settings(
        radar_config.get("center_lat"), radar_config.get("center_lon"), radar_config.get("range_mi"))

    return {
        "center_lat": latitude,
        "center_lon": longitude,
        "range_mi": radius,
        # refresh_seconds is the screen redraw interval.
        # api_poll_seconds is the requested ADS-B API interval.
        # minimum_api_poll_seconds is a visible safety floor.
        # Effective API interval = max(api_poll_seconds, minimum_api_poll_seconds).
        "refresh_seconds": max(1, radar_config.getint("refresh_seconds", fallback=1)),
        "requested_api_poll_seconds": max(1, radar_config.getint("api_poll_seconds", fallback=60)),
        "minimum_api_poll_seconds": max(1, radar_config.getint("minimum_api_poll_seconds", fallback=15)),
        "max_backoff_seconds": max(60, radar_config.getint("max_backoff_seconds", fallback=300)),
        "cache_file": radar_config.get("cache_file", fallback="/tmp/plane-radar-aircraft-cache.json"),
        "save_preview": display_config.getboolean("save_preview"),
        "preview_file": display_config.get("preview_file"),
        "show_heading_lines": display_config.getboolean("show_heading_lines"),
        "heading_line_length": display_config.getint("heading_line_length"),
        "heading_line_gap": display_config.getint("heading_line_gap"),
        "heading_line_width": display_config.getint("heading_line_width"),
    }


ARGS = parse_args()
APP_CONFIG = load_config()

CENTER_LAT = APP_CONFIG["center_lat"]
CENTER_LON = APP_CONFIG["center_lon"]
RANGE_MI = APP_CONFIG["range_mi"]
REFRESH_SECONDS = APP_CONFIG["refresh_seconds"]
REQUESTED_API_POLL_SECONDS = APP_CONFIG["requested_api_poll_seconds"]
MINIMUM_API_POLL_SECONDS = APP_CONFIG["minimum_api_poll_seconds"]
API_POLL_SECONDS = max(REQUESTED_API_POLL_SECONDS, MINIMUM_API_POLL_SECONDS)
MAX_BACKOFF_SECONDS = APP_CONFIG["max_backoff_seconds"]
CACHE_FILE = APP_CONFIG["cache_file"]
SAVE_PREVIEW = APP_CONFIG["save_preview"]
PREVIEW_FILE = APP_CONFIG["preview_file"]
SHOW_HEADING_LINES = APP_CONFIG["show_heading_lines"]
HEADING_LINE_LENGTH = APP_CONFIG["heading_line_length"]
HEADING_LINE_GAP = APP_CONFIG["heading_line_gap"]
HEADING_LINE_WIDTH = APP_CONFIG["heading_line_width"]


def current_radar_settings():
    return CENTER_LAT, CENTER_LON, RANGE_MI


def apply_radar_settings(latitude, longitude, radius):
    """Save atomically before changing the active center/range. Keep other options."""
    global CENTER_LAT, CENTER_LON, RANGE_MI
    values = validate_radar_settings(latitude, longitude, radius)
    if values == current_radar_settings():
        return False
    config = configparser.ConfigParser(interpolation=None)
    config.read(CONFIG_PATH, encoding="utf-8")
    if not config.has_section("radar"):
        config.add_section("radar")
    for key, value in zip(("center_lat", "center_lon", "range_mi"), values):
        config.set("radar", key, repr(value))
    directory = os.path.dirname(os.path.abspath(CONFIG_PATH))
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory,
                                         prefix=".radar-settings-", suffix=".tmp", delete=False) as handle:
            temporary = handle.name
            config.write(handle)
            handle.flush()
            os.fsync(handle.fileno())
        if os.path.exists(CONFIG_PATH):
            os.chmod(temporary, stat.S_IMODE(os.stat(CONFIG_PATH).st_mode))
        os.replace(temporary, CONFIG_PATH)
        temporary = None
    finally:
        if temporary is not None:
            os.unlink(temporary)
    CENTER_LAT, CENTER_LON, RANGE_MI = values
    APP_CONFIG.update(center_lat=CENTER_LAT, center_lon=CENTER_LON, range_mi=RANGE_MI)
    return True


class SettingsEditor:
    """Numeric entry state shared by the touch keypad and physical keyboard."""
    def __init__(self):
        self.values = [str(value) for value in current_radar_settings()]
        self.active = 0
        self.selected = True
        self.error = ""

    def select(self, index):
        self.active = index % 3
        self.selected = True
        self.error = ""

    def insert(self, text):
        for character in text:
            if character not in "0123456789.-":
                continue
            value = "" if self.selected else self.values[self.active]
            if character == "." and "." in value:
                continue
            if character == "-" and value:
                continue
            if len(value) >= 20:
                continue
            if character == "." and value in ("", "-"):
                value += "0"
            self.values[self.active] = value + character
            self.selected = False
            self.error = ""

    def key(self, label):
        value = self.values[self.active]
        if label == "CLR":
            self.values[self.active] = ""
            self.selected = False
        elif label == "DEL":
            self.values[self.active] = "" if self.selected else value[:-1]
            self.selected = False
        elif label == "+/-":
            self.values[self.active] = value[1:] if value.startswith("-") else "-" + value
            self.selected = False
        elif label == "NEXT":
            self.select(self.active + 1)
        else:
            self.insert(label)
        self.error = ""

    def save(self):
        try:
            return apply_radar_settings(*self.values)
        except SettingsValidationError as error:
            self.active = error.field
            self.selected = True
            self.error = str(error)
        except (OSError, configparser.Error) as error:
            self.error = "Could not save. Check config permissions."
            print(f"Could not save radar settings: {error}")
        return None


# -----------------------------
# DISPLAY LAYOUT
# -----------------------------

WIDTH = 1920
HEIGHT = 1080
DRAW_SCALE = 1.0
COMPACT_LAYOUT = False

MARGIN = 28
RADAR_LEFT = MARGIN
RADAR_TOP = MARGIN
RADAR_SIZE = 1024
CENTER_X = RADAR_LEFT + RADAR_SIZE // 2
CENTER_Y = RADAR_TOP + RADAR_SIZE // 2
RADAR_RADIUS = RADAR_SIZE // 2 - 34
SIDEBAR_X = RADAR_LEFT + RADAR_SIZE + MARGIN
SIDEBAR_W = WIDTH - SIDEBAR_X - MARGIN

COLOR_BG = (2, 8, 20)
COLOR_PANEL_BG = (6, 17, 34)
COLOR_PANEL_LINE = (0, 115, 95)
COLOR_RING_MAJOR = (0, 210, 105)
COLOR_RING_MINOR = (0, 105, 75)
COLOR_TEXT = (225, 235, 235)
COLOR_TEXT_DIM = (155, 210, 175)
COLOR_OWN_SHIP = (255, 255, 255)
COLOR_AIRCRAFT = (255, 70, 70)
COLOR_HEADING_LINE = (180, 80, 255)
COLOR_LABEL = (245, 245, 245)
COLOR_TYPE = (255, 190, 80)
COLOR_ALTITUDE = (80, 205, 255)
COLOR_WARN = (255, 190, 80)
COLOR_OK = (85, 235, 145)
COLOR_CACHED = (255, 190, 80)


# -----------------------------
# FONT HELPERS
# -----------------------------

def load_font(size, bold=False, monospace=False):
    paths = []
    if monospace:
        suffix = "-Bold" if bold else ""
        paths.append(f"/usr/share/fonts/truetype/dejavu/DejaVuSansMono{suffix}.ttf")
    if bold:
        paths.append("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    paths.extend([
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ])
    if os.name == "nt":
        font_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        filename = ("consolab.ttf" if bold else "consola.ttf") if monospace else (
            "segoeuib.ttf" if bold else "segoeui.ttf"
        )
        paths.append(os.path.join(font_dir, filename))

    for path in paths:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass

    return ImageFont.load_default()


FONT_TINY = load_font(22)
FONT_SMALL = load_font(26)
FONT_MED = load_font(34)
FONT_BOLD = load_font(34, bold=True)
FONT_TITLE = load_font(54)
FONT_VALUE = load_font(52, bold=True)
FONT_LABEL_PANEL = load_font(24, bold=True)
FONT_PANEL = load_font(28)


def scaled(value, minimum=1):
    return max(minimum, int(round(value * DRAW_SCALE)))


def configure_layout(width, height):
    global WIDTH, HEIGHT, DRAW_SCALE, COMPACT_LAYOUT
    global MARGIN, RADAR_LEFT, RADAR_TOP, RADAR_SIZE, CENTER_X, CENTER_Y, RADAR_RADIUS
    global SIDEBAR_X, SIDEBAR_W
    global FONT_TINY, FONT_SMALL, FONT_MED, FONT_BOLD, FONT_TITLE, FONT_VALUE, FONT_LABEL_PANEL, FONT_PANEL

    WIDTH = max(1, int(width))
    HEIGHT = max(1, int(height))
    COMPACT_LAYOUT = WIDTH < 800 or HEIGHT < 480

    if COMPACT_LAYOUT:
        # A native 480x320 composition, centered on other small window sizes.
        DRAW_SCALE = min(WIDTH / 480.0, HEIGHT / 320.0)
        MARGIN = scaled(8)
        RADAR_LEFT = max(0, (WIDTH - scaled(480)) // 2)
        RADAR_TOP = max(0, (HEIGHT - scaled(320)) // 2)
        RADAR_SIZE = scaled(320)
        CENTER_X = RADAR_LEFT + scaled(160)
        CENTER_Y = RADAR_TOP + scaled(160)
        RADAR_RADIUS = scaled(134)
        SIDEBAR_X = RADAR_LEFT + scaled(328)
        SIDEBAR_W = scaled(144)
        FONT_TINY = load_font(scaled(11), monospace=True)
        FONT_SMALL = load_font(scaled(12), monospace=True)
        FONT_MED = load_font(scaled(14), monospace=True)
        FONT_BOLD = load_font(scaled(14), bold=True, monospace=True)
        FONT_TITLE = load_font(scaled(22), bold=True, monospace=True)
        FONT_VALUE = load_font(scaled(28), bold=True, monospace=True)
        FONT_LABEL_PANEL = load_font(scaled(11), bold=True, monospace=True)
        FONT_PANEL = load_font(scaled(18), monospace=True)
        return

    DRAW_SCALE = min(WIDTH, HEIGHT) / 1080.0
    MARGIN = scaled(28)

    # Keep the radar large and crisp, but reserve a dedicated right-hand panel.
    preferred_sidebar = max(scaled(380), int(WIDTH * 0.30))
    RADAR_SIZE = min(HEIGHT - (MARGIN * 2), WIDTH - preferred_sidebar - (MARGIN * 3))

    # Fallback for smaller displays/windowed testing.
    if RADAR_SIZE < scaled(420):
        RADAR_SIZE = min(HEIGHT - (MARGIN * 2), WIDTH - (MARGIN * 2))
        preferred_sidebar = 0

    RADAR_LEFT = MARGIN
    RADAR_TOP = (HEIGHT - RADAR_SIZE) // 2
    CENTER_X = RADAR_LEFT + RADAR_SIZE // 2
    CENTER_Y = RADAR_TOP + RADAR_SIZE // 2
    RADAR_RADIUS = RADAR_SIZE // 2 - scaled(38)

    SIDEBAR_X = RADAR_LEFT + RADAR_SIZE + MARGIN
    SIDEBAR_W = max(0, WIDTH - SIDEBAR_X - MARGIN)

    # Font sizes are based on screen height so 720p/1080p/4K all stay proportional.
    FONT_TINY = load_font(scaled(18, 12))
    FONT_SMALL = load_font(scaled(22, 14))
    FONT_MED = load_font(scaled(28, 18))
    FONT_BOLD = load_font(scaled(30, 18), bold=True)
    FONT_TITLE = load_font(scaled(54, 28))
    FONT_VALUE = load_font(scaled(52, 26), bold=True)
    FONT_LABEL_PANEL = load_font(scaled(23, 14), bold=True)
    FONT_PANEL = load_font(scaled(27, 16))


# -----------------------------
# GEO MATH
# -----------------------------

def haversine_mi(lat1, lon1, lat2, lon2):
    earth_radius_mi = 3958.8
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    a = min(1.0, max(0.0, a))
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius_mi * c


def bearing_deg(lat1, lon1, lat2, lon2):
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def polar_to_screen(distance_mi, bearing, max_range_mi):
    scale = min(distance_mi / max_range_mi, 1.0)
    radius = scale * RADAR_RADIUS
    angle = math.radians(bearing)
    x = CENTER_X + math.sin(angle) * radius
    y = CENTER_Y - math.cos(angle) * radius
    return int(x), int(y)



# -----------------------------
# AIRCRAFT CACHE
# -----------------------------

def load_aircraft_cache():
    """Load the last good aircraft list from disk so restarts do not start blank."""
    try:
        if not os.path.exists(CACHE_FILE):
            return [], None
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            payload = json.load(f)
        aircraft = payload.get("aircraft", [])
        fetched_at = payload.get("fetched_at")
        context = tuple(payload.get(key) for key in ("center_lat", "center_lon", "range_mi"))
        if context != current_radar_settings():
            return [], None
        if not isinstance(aircraft, list):
            return [], None
        if fetched_at is None or not isinstance(fetched_at, (int, float)) or not math.isfinite(fetched_at):
            return [], None
        print(f"Loaded cached aircraft from {CACHE_FILE}: {len(aircraft)} aircraft")
        return aircraft, fetched_at
    except Exception as e:
        print(f"Could not load aircraft cache: {e}")
        return [], None


def save_aircraft_cache(aircraft, fetched_at):
    """Persist the last successful API result."""
    try:
        cache_dir = os.path.dirname(CACHE_FILE)
        if cache_dir:
            os.makedirs(cache_dir, exist_ok=True)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump({"fetched_at": fetched_at, "aircraft": aircraft,
                       "center_lat": CENTER_LAT, "center_lon": CENTER_LON, "range_mi": RANGE_MI}, f)
    except Exception as e:
        print(f"Could not save aircraft cache: {e}")

# -----------------------------
# ADS-B DATA
# -----------------------------

def fetch_aircraft(center_lat=None, center_lon=None, range_mi=None):
    """
    Fetch aircraft once.

    Returns:
        {
            "ok": bool,
            "aircraft": list | None,
            "retry_after": int | None,
            "message": str,
        }

    Important: this function is only called by the feed scheduler,
    not every screen redraw. That prevents accidental API hammering.
    """
    # Offline previews need Pillow only; live operation still requires requests.
    import requests

    center_lat = CENTER_LAT if center_lat is None else center_lat
    center_lon = CENTER_LON if center_lon is None else center_lon
    range_mi = RANGE_MI if range_mi is None else range_mi
    # The endpoint takes nautical miles; the scope and editor use statute miles.
    # Round the search up, then filter to the exact displayed range when drawing.
    nautical_radius = max(1, math.ceil(range_mi / MILES_PER_NAUTICAL_MILE))
    url = f"https://opendata.adsb.fi/api/v3/lat/{center_lat}/lon/{center_lon}/dist/{nautical_radius}"

    try:
        response = requests.get(url, timeout=8)

        if response.status_code == 429:
            retry_after = None
            retry_after_header = response.headers.get("Retry-After")
            if retry_after_header:
                try:
                    retry_after = int(float(retry_after_header))
                except ValueError:
                    retry_after = None

            message = "429 Too Many Requests"
            if retry_after:
                message += f" | Retry-After: {retry_after}s"

            print(f"ADS-B fetch rate limited: {message} | keeping last good data")
            return {"ok": False, "aircraft": None, "retry_after": retry_after, "message": message}

        response.raise_for_status()
        data = response.json()
        aircraft = data.get("ac", [])
        print(f"API aircraft: {len(aircraft)} | API total: {data.get('total', 'n/a')}")
        return {"ok": True, "aircraft": aircraft, "retry_after": None, "message": "OK",
                "fetched_at": time.time()}

    except Exception as e:
        message = str(e)
        print(f"ADS-B fetch failed: {message} | keeping last good data")
        return {"ok": False, "aircraft": None, "retry_after": None, "message": message}


# -----------------------------
# AIRCRAFT FEED SCHEDULER
# -----------------------------


class AircraftFeed:
    """One in-flight request; UI stays responsive while the network is slow."""
    def __init__(self, executor=None):
        self.aircraft, self.fetched_at = load_aircraft_cache()
        self.context = current_radar_settings()
        self.status = "cached" if self.fetched_at is not None else "waiting"
        self.next_fetch = 0.0
        self.failures = 0
        self.rate_limits = 0
        self.pending = None
        self.pending_context = None
        self.executor = executor or ThreadPoolExecutor(max_workers=1)

    def tick(self, now=None, wall_time=None):
        now = time.monotonic() if now is None else now
        wall_time = time.time() if wall_time is None else wall_time
        context = current_radar_settings()
        if context != self.context:
            self.context = context
            self.aircraft, self.fetched_at = [], None
            self.status = "waiting"
        if self.pending is not None and self.pending.done():
            try:
                result = self.pending.result()
            except Exception as error:
                result = {"ok": False, "message": str(error), "retry_after": None}
                print(f"ADS-B worker failed: {error}")
            if result["ok"]:
                self.failures = self.rate_limits = 0
                if self.pending_context == context:
                    self.aircraft = result["aircraft"]
                    self.fetched_at = result.get("fetched_at", wall_time)
                    self.status = "live"
                    save_aircraft_cache(self.aircraft, self.fetched_at)
            else:
                self.failures += 1
                if "429" in result.get("message", ""):
                    self.rate_limits += 1
                    wait = min(MAX_BACKOFF_SECONDS, API_POLL_SECONDS * 2 ** min(self.rate_limits, 4))
                    wait = max(wait, result.get("retry_after") or 0)
                else:
                    wait = min(MAX_BACKOFF_SECONDS, API_POLL_SECONDS * self.failures)
                self.next_fetch = now + max(API_POLL_SECONDS, wait)
                self.status = "cached" if self.fetched_at is not None else "waiting"
            self.pending = None
        if self.pending is None and now >= self.next_fetch:
            self.pending_context = context
            self.pending = self.executor.submit(fetch_aircraft, *context)
            self.next_fetch = now + API_POLL_SECONDS

    def snapshot(self, wall_time=None):
        wall_time = time.time() if wall_time is None else wall_time
        age = None if self.fetched_at is None else max(0, int(wall_time - self.fetched_at))
        status = self.status
        if self.fetched_at is not None and age > 3:
            status = "cached"
        return self.aircraft, status, age, self.fetched_at

    def close(self):
        self.executor.shutdown(wait=False, cancel_futures=True)


# -----------------------------
# AIRCRAFT FIELD HELPERS
# -----------------------------

def format_altitude(ac):
    alt = ac.get("alt_baro")
    if alt is None or alt == "ground":
        alt = ac.get("alt_geom")
    if alt == "ground":
        return "GND"
    if isinstance(alt, (int, float)):
        return f"{int(round(alt))} ft"
    return ""


def get_callsign(ac):
    return str(ac.get("flight") or ac.get("r") or ac.get("hex") or "").strip()


def get_aircraft_type(ac):
    return str(ac.get("t") or ac.get("type") or ac.get("desc") or "").strip()


def get_aircraft_heading(ac):
    for key in ("track", "true_track", "heading", "mag_heading", "nav_heading"):
        value = ac.get(key)
        if value is None:
            continue
        try:
            return float(value) % 360
        except (TypeError, ValueError):
            continue
    return None


_LOCAL_IP_CACHE = {"value": None, "time": 0}


def get_local_ip():
    # Do not do a network socket check every frame. Cache it for 60 seconds.
    now = time.time()
    if _LOCAL_IP_CACHE["value"] is not None and now - _LOCAL_IP_CACHE["time"] < 60:
        return _LOCAL_IP_CACHE["value"]

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            value = s.getsockname()[0]
    except Exception:
        value = "unknown"

    _LOCAL_IP_CACHE["value"] = value
    _LOCAL_IP_CACHE["time"] = now
    return value


# -----------------------------
# DRAWING HELPERS
# -----------------------------

def draw_centered_text(draw, text, center_x, y, font, fill):
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    draw.text((center_x - text_width // 2, y), text, font=font, fill=fill)


def draw_heading_line(draw, x, y, heading_deg):
    if not SHOW_HEADING_LINES or heading_deg is None:
        return
    try:
        heading_deg = float(heading_deg)
    except (TypeError, ValueError):
        return

    radians = math.radians(heading_deg)
    dx = math.sin(radians)
    dy = -math.cos(radians)
    gap = scaled(HEADING_LINE_GAP)
    length = scaled(HEADING_LINE_LENGTH)

    draw.line(
        [(x + dx * gap, y + dy * gap), (x + dx * length, y + dy * length)],
        fill=COLOR_HEADING_LINE,
        width=scaled(HEADING_LINE_WIDTH),
    )


def draw_aircraft_symbol(draw, x, y, track):
    dot_radius = scaled(4)

    if track is None:
        draw.ellipse((x - dot_radius, y - dot_radius, x + dot_radius, y + dot_radius), fill=COLOR_AIRCRAFT)
        return

    try:
        track = float(track)
    except (TypeError, ValueError):
        draw.ellipse((x - dot_radius, y - dot_radius, x + dot_radius, y + dot_radius), fill=COLOR_AIRCRAFT)
        return

    draw_heading_line(draw, x, y, track)

    heading = math.radians(track)
    size = scaled(10)
    nose = (int(x + math.sin(heading) * size), int(y - math.cos(heading) * size))
    left = (int(x + math.sin(heading + 2.4) * size), int(y - math.cos(heading + 2.4) * size))
    right = (int(x + math.sin(heading - 2.4) * size), int(y - math.cos(heading - 2.4) * size))
    draw.polygon([nose, left, right], fill=COLOR_AIRCRAFT)


def draw_aircraft_label(draw, x, y, callsign, aircraft_type, altitude):
    callsign = str(callsign).strip()[:8] if callsign else ""
    aircraft_type = str(aircraft_type).strip()[:8] if aircraft_type else ""
    altitude = str(altitude).strip() if altitude else ""

    lines = []
    if callsign:
        lines.append((callsign, COLOR_LABEL))
    if aircraft_type:
        lines.append((aircraft_type, COLOR_TYPE))
    if altitude:
        lines.append((altitude, COLOR_ALTITUDE))
    if not lines:
        return

    line_gap = scaled(2)
    line_height = scaled(22)
    text_width = 0
    for line_text, _ in lines:
        bbox = draw.textbbox((0, 0), line_text, font=FONT_TINY)
        text_width = max(text_width, bbox[2] - bbox[0])

    text_height = len(lines) * line_height + (len(lines) - 1) * line_gap
    tx = x + scaled(12)
    ty = y - scaled(18)

    radar_right = RADAR_LEFT + RADAR_SIZE
    radar_bottom = RADAR_TOP + RADAR_SIZE

    if tx + text_width > radar_right - scaled(8):
        tx = x - text_width - scaled(12)
    if ty < RADAR_TOP + scaled(8):
        ty = y + scaled(12)
    if ty + text_height > radar_bottom - scaled(8):
        ty = radar_bottom - scaled(8) - text_height
    for i, (line_text, line_color) in enumerate(lines):
        draw.text((tx, ty + i * (line_height + line_gap)), line_text, fill=line_color, font=FONT_TINY)


def panel_text(draw, x, y, label, value, value_color=COLOR_TEXT, small_value=False):
    draw.text((x, y), label.upper(), font=FONT_LABEL_PANEL, fill=COLOR_TEXT_DIM)
    value_font = FONT_PANEL if small_value else FONT_VALUE
    draw.text((x, y + scaled(28)), str(value), font=value_font, fill=value_color)
    return y + (scaled(88) if small_value else scaled(110))


def draw_sidebar(draw, plotted, api_count, api_status, cache_age_seconds, last_update_time):
    if SIDEBAR_W <= scaled(260):
        return

    panel_left = SIDEBAR_X
    panel_right = WIDTH - MARGIN
    panel_top = RADAR_TOP
    panel_bottom = RADAR_TOP + RADAR_SIZE

    draw.rectangle((panel_left, panel_top, panel_right, panel_bottom), fill=COLOR_PANEL_BG)
    draw.line((panel_left, panel_top, panel_left, panel_bottom), fill=COLOR_PANEL_LINE, width=scaled(2))

    x = panel_left + scaled(34)
    y = panel_top + scaled(36)

    draw.text((x, y), "Plane", font=FONT_TITLE, fill=COLOR_TEXT)
    draw.text((x, y + scaled(60)), "Radar", font=FONT_TITLE, fill=COLOR_TEXT)
    y += scaled(140)
    draw.line((x, y, panel_right - scaled(28), y), fill=COLOR_PANEL_LINE, width=scaled(1))
    y += scaled(24)

    y = panel_text(draw, x, y, "Aircraft", plotted)

    range_km = RANGE_MI * 1.60934
    range_text = f"{RANGE_MI:g} mi / {range_km:.0f} km"
    y = panel_text(draw, x, y, "Range", range_text, small_value=True)

    ip_addr = get_local_ip()
    wifi_value = "CONNECTED" if ip_addr != "unknown" else "UNKNOWN"
    y = panel_text(draw, x, y, "Network", wifi_value, COLOR_OK if ip_addr != "unknown" else COLOR_WARN, small_value=True)
    draw.text((x, y - scaled(36)), ip_addr, font=FONT_PANEL, fill=COLOR_TEXT)
    y += scaled(14)

    y = panel_text(draw, x, y, "Lat", f"{CENTER_LAT:.4f}", small_value=True)
    y = panel_text(draw, x, y, "Lon", f"{CENTER_LON:.4f}", small_value=True)

    # Keep status near the bottom of the panel.
    status_y = max(y, panel_bottom - scaled(180))
    draw.line((x, status_y - scaled(18), panel_right - scaled(28), status_y - scaled(18)), fill=COLOR_PANEL_LINE, width=scaled(1))

    if api_status == "demo":
        status_text = "DEMO"
        status_color = COLOR_CACHED
    elif api_status == "live":
        status_text = "LIVE"
        status_color = COLOR_OK
    elif api_status == "cached":
        status_text = f"CACHED {cache_age_seconds}s" if cache_age_seconds is not None else "CACHED"
        status_color = COLOR_CACHED
    else:
        status_text = "WAITING"
        status_color = COLOR_WARN

    draw.text((x, status_y), "API", font=FONT_LABEL_PANEL, fill=COLOR_TEXT_DIM)
    draw.text((x, status_y + scaled(30)), status_text, font=FONT_PANEL, fill=status_color)

    if last_update_time is not None:
        updated = time.strftime("%H:%M:%S", time.localtime(last_update_time))
        draw.text((x, status_y + scaled(70)), f"Updated {updated}", font=FONT_PANEL, fill=COLOR_TEXT)

    draw.text((x, panel_bottom - scaled(40)), f"API poll {API_POLL_SECONDS}s | API {api_count}", font=FONT_SMALL, fill=COLOR_TEXT_DIM)


# -----------------------------
# RADAR DRAWING
# -----------------------------

def fit_text(draw, text, font, max_width):
    text = str(text)
    if draw.textlength(text, font=font) <= max_width:
        return text
    while text and draw.textlength(text + "...", font=font) > max_width:
        text = text[:-1]
    return text + "..." if text else ""


def settings_button_rect():
    if COMPACT_LAYOUT:
        return (SIDEBAR_X, RADAR_TOP + scaled(260),
                SIDEBAR_X + SIDEBAR_W, RADAR_TOP + scaled(310))
    return (WIDTH - MARGIN - scaled(150), RADAR_TOP + scaled(26),
            WIDTH - MARGIN - scaled(20), RADAR_TOP + scaled(78))


def hit_rect(position, rectangle):
    return (rectangle[0] <= position[0] < rectangle[2]
            and rectangle[1] <= position[1] < rectangle[3])


def draw_settings_button(draw):
    rectangle = settings_button_rect()
    draw.rectangle(rectangle, fill=(7, 28, 13), outline=(33, 130, 66), width=scaled(1))
    draw.text(((rectangle[0] + rectangle[2]) // 2, (rectangle[1] + rectangle[3]) // 2),
              "SETTINGS", font=FONT_BOLD if COMPACT_LAYOUT else FONT_SMALL,
              fill=(103, 246, 141), anchor="mm")


def close_button_rect(width, height):
    factor = min(width / 480.0, height / 320.0)
    return tuple(round(value * factor) for value in (8, 6, 52, 38))


def draw_close_button(image):
    draw = ImageDraw.Draw(image)
    rectangle = close_button_rect(*image.size)
    factor = min(image.width / 480.0, image.height / 320.0)
    draw.rectangle(rectangle, fill=(7, 28, 13), outline=(33, 130, 66),
                   width=max(1, round(factor)))
    draw.text(((rectangle[0] + rectangle[2]) // 2, (rectangle[1] + rectangle[3]) // 2),
              "X", font=load_font(max(1, round(20 * factor)), bold=True, monospace=True),
              fill=(103, 246, 141), anchor="mm")


def settings_controls(width, height):
    factor = min(width / 480.0, height / 320.0)
    left, top = (width - 480 * factor) / 2, (height - 320 * factor) / 2

    def rectangle(x1, y1, x2, y2):
        return tuple(round(value) for value in (left + x1 * factor, top + y1 * factor,
                                                left + x2 * factor, top + y2 * factor))

    labels = ("7", "8", "9", "4", "5", "6", "1", "2", "3", "+/-", "0", ".", "CLR", "DEL", "NEXT")
    keys = []
    for index, label in enumerate(labels):
        column, row = index % 3, index // 3
        x, y = 276 + column * 66, 44 + row * 46
        keys.append((label, rectangle(x, y, x + 60, y + 40)))
    return {"factor": factor, "left": left, "top": top,
            "fields": [rectangle(12, y, 258, y + 50) for y in (44, 100, 156)],
            "keys": keys, "cancel": rectangle(12, 266, 126, 310),
            "save": rectangle(138, 266, 258, 310)}


def draw_settings_form(editor, width, height):
    controls = settings_controls(width, height)
    factor, left, top = controls["factor"], controls["left"], controls["top"]
    background, green, dim = (1, 7, 3), (103, 246, 141), (100, 165, 115)
    image = Image.new("RGB", (width, height), background)
    draw = ImageDraw.Draw(image)
    font = lambda size, bold=False: load_font(max(1, round(size * factor)), bold=bold, monospace=True)
    small, value_font, button_font = font(11), font(18), font(14, True)

    def text(x, y, value, face, color=green):
        draw.text((round(left + x * factor), round(top + y * factor)), value,
                  font=face, fill=color, anchor="lt")

    text(62, 12, "RADAR SETTINGS", font(18, True))
    text(281, 17, "DECIMAL DEGREES", small, dim)
    for index, (label, rectangle) in enumerate(zip(("LATITUDE", "LONGITUDE", "RANGE (MILES)"), controls["fields"])):
        active = editor.active == index
        draw.rectangle(rectangle, fill=(4, 18, 8), outline=green if active else (33, 80, 45),
                       width=max(1, round(factor)))
        x, y = rectangle[0] + round(9 * factor), rectangle[1] + round(6 * factor)
        draw.text((x, y), label, font=small, fill=green if active else dim, anchor="lt")
        y += round(18 * factor)
        if active and editor.selected:
            draw.rectangle((x - round(2 * factor), y - round(2 * factor),
                            rectangle[2] - round(7 * factor), rectangle[3] - round(5 * factor)),
                           fill=(15, 58, 28))
        value = fit_text(draw, editor.values[index], value_font, rectangle[2] - x - round(8 * factor))
        draw.text((x, y), value, font=value_font, fill=green, anchor="lt")

    hints = ("-90 to 90; negative = south", "-180 to 180; negative = west", "0.1 to 250 miles")
    message = editor.error or hints[editor.active]
    words, lines, line = message.split(), [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if line and draw.textlength(candidate, font=small) > 246 * factor:
            lines.append(line)
            line = word
        else:
            line = candidate
    lines.append(line)
    for index, line in enumerate(lines[:2]):
        text(12, 218 + index * 14, line, small, (240, 181, 95) if editor.error else dim)
    if not editor.error:
        text(12, 240, "Type to replace; Tab = next", small, dim)

    for label, rectangle in controls["keys"] + [("CANCEL", controls["cancel"]), ("SAVE", controls["save"])]:
        saving = label == "SAVE"
        draw.rectangle(rectangle, fill=green if saving else (7, 28, 13),
                       outline=(33, 130, 66), width=max(1, round(factor)))
        draw.text(((rectangle[0] + rectangle[2]) // 2, (rectangle[1] + rectangle[3]) // 2),
                  label, font=button_font, fill=background if saving else green, anchor="mm")
    text(281, 287, "TAP A FIELD, THEN", small, dim)
    text(281, 302, "ENTER ITS VALUE", small, dim)
    draw_close_button(image)
    return image


def draw_compact_radar(aircraft, api_status, cache_age_seconds, last_update_time):
    background = (1, 7, 3)
    grid = (13, 57, 30)
    ring = (33, 130, 66)
    green = (103, 246, 141)
    dim = (78, 143, 95)
    amber = (230, 181, 88)
    img = Image.new("RGB", (WIDTH, HEIGHT), background)
    draw = ImageDraw.Draw(img)
    px = lambda value: RADAR_LEFT + scaled(value, 0)
    py = lambda value: RADAR_TOP + scaled(value, 0)
    def text_at(x, y, text, font, color, max_width=None):
        text = str(text)
        if max_width is not None:
            text = fit_text(draw, text, font, max_width)
        draw.text((x, y), text, font=font, fill=color, anchor="lt")

    for fraction in (0.25, 0.5, 0.75, 1.0):
        radius = int(RADAR_RADIUS * fraction)
        draw.ellipse((CENTER_X - radius, CENTER_Y - radius,
                      CENTER_X + radius, CENTER_Y + radius),
                     outline=ring if fraction == 1.0 else grid, width=scaled(1))
    draw.line((CENTER_X - RADAR_RADIUS, CENTER_Y,
               CENTER_X + RADAR_RADIUS, CENTER_Y), fill=grid, width=scaled(1))
    draw.line((CENTER_X, CENTER_Y - RADAR_RADIUS,
               CENTER_X, CENTER_Y + RADAR_RADIUS), fill=grid, width=scaled(1))
    for degrees in range(0, 360, 30):
        angle = math.radians(degrees)
        inner = RADAR_RADIUS - scaled(5)
        draw.line((CENTER_X + math.sin(angle) * inner,
                   CENTER_Y - math.cos(angle) * inner,
                   CENTER_X + math.sin(angle) * RADAR_RADIUS,
                   CENTER_Y - math.cos(angle) * RADAR_RADIUS),
                  fill=ring, width=scaled(1))

    for direction, x, y in (("N", 156, 7), ("S", 156, 299),
                             ("W", 7, 154), ("E", 303, 154)):
        text_at(px(x), py(y), direction, FONT_BOLD, dim)
    draw.line((CENTER_X - scaled(4), CENTER_Y, CENTER_X + scaled(4), CENTER_Y), fill=green)
    draw.line((CENTER_X, CENTER_Y - scaled(4), CENTER_X, CENTER_Y + scaled(4)), fill=green)

    targets = []
    for ac in aircraft:
        if not isinstance(ac, dict):
            continue
        try:
            lat, lon = float(ac["lat"]), float(ac["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (math.isfinite(lat) and math.isfinite(lon)
                and -90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        distance = haversine_mi(CENTER_LAT, CENTER_LON, lat, lon)
        if RANGE_MI <= 0 or distance > RANGE_MI:
            continue
        x, y = polar_to_screen(distance, bearing_deg(CENTER_LAT, CENTER_LON, lat, lon), RANGE_MI)
        targets.append((distance, get_callsign(ac), ac, x, y))
        heading = get_aircraft_heading(ac)
        if SHOW_HEADING_LINES and heading is not None and math.isfinite(heading):
            angle = math.radians(heading)
            draw.line((x, y, x + math.sin(angle) * scaled(8),
                       y - math.cos(angle) * scaled(8)), fill=ring, width=scaled(1))
        radius = scaled(2)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=green)

    # Fixed label offset; nearby traffic never changes a label's position.
    # Allow overlaps, keeping the text within the scope's display area.
    for _, callsign, ac, x, y in sorted(targets, key=lambda target: target[1]):
        lines = [(callsign[:8] or "UNKNOWN", FONT_SMALL, green)]
        altitude = format_altitude(ac)
        if altitude:
            lines.append((altitude, FONT_TINY, dim))
        width = int(math.ceil(max(draw.textlength(line, font=font) for line, font, _ in lines)))
        height = scaled(12) * len(lines)
        tx = min(max(x + scaled(8), px(16)), px(304) - width)
        ty = min(max(y - height, py(24)), py(296) - height)
        for index, (line, font, color) in enumerate(lines):
            text_at(tx, ty + index * scaled(12), line, font, color)

    # Keep every blip visible above overlapping text in dense traffic.
    for _, _, _, x, y in targets:
        radius = scaled(2)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=green)

    draw.line((px(320), py(8), px(320), py(312)), fill=grid, width=scaled(1))
    panel_x = SIDEBAR_X

    def panel(y, value, font, color=green):
        text_at(panel_x, py(y), value, font, color, SIDEBAR_W)

    panel(14, "FLIGHT RADAR", FONT_BOLD)
    for y in (68, 181):
        draw.line((panel_x, py(y), panel_x + SIDEBAR_W, py(y)), fill=grid, width=scaled(1))
    panel(80, "AIRCRAFT", FONT_LABEL_PANEL, dim)
    panel(96, len(targets), FONT_VALUE)
    panel(136, "RANGE", FONT_LABEL_PANEL, dim)
    panel(152, f"{RANGE_MI:g} MI", FONT_PANEL)
    status = {"live": "LIVE", "cached": "CACHED", "demo": "DEMO"}.get(api_status, "WAITING")
    panel(43, status, FONT_BOLD, green if api_status == "live" else amber)
    if api_status == "demo":
        age = "SAMPLE"
    elif cache_age_seconds is None:
        age = "--"
    else:
        seconds = max(0, int(cache_age_seconds))
        age = (f"{seconds}s" if seconds < 60 else f"{seconds // 60}m" if seconds < 3600
               else f"{seconds // 3600}h" if seconds < 86400 else f"{seconds // 86400}d")
    status_width = draw.textlength(status, font=FONT_BOLD)
    age = fit_text(draw, age, FONT_TINY, max(0, SIDEBAR_W - status_width - scaled(8)))
    text_at(panel_x + SIDEBAR_W - draw.textlength(age, font=FONT_TINY), py(46), age, FONT_TINY, dim)
    panel(194, "CENTER", FONT_LABEL_PANEL, dim)
    panel(212, f"LAT {CENTER_LAT:.5f}", FONT_SMALL)
    panel(232, f"LON {CENTER_LON:.5f}", FONT_SMALL)
    draw_settings_button(draw)
    draw_close_button(img)
    return img, len(targets)


def draw_radar(aircraft, api_status="waiting", cache_age_seconds=None, last_update_time=None):
    if COMPACT_LAYOUT:
        return draw_compact_radar(aircraft, api_status, cache_age_seconds, last_update_time)

    img = Image.new("RGB", (WIDTH, HEIGHT), COLOR_BG)
    draw = ImageDraw.Draw(img)

    # Radar screen background.
    draw.rectangle((RADAR_LEFT, RADAR_TOP, RADAR_LEFT + RADAR_SIZE, RADAR_TOP + RADAR_SIZE), fill=COLOR_BG)

    # Main radar circle.
    draw.ellipse(
        (CENTER_X - RADAR_RADIUS, CENTER_Y - RADAR_RADIUS, CENTER_X + RADAR_RADIUS, CENTER_Y + RADAR_RADIUS),
        outline=COLOR_RING_MAJOR,
        width=scaled(2),
    )

    # Range rings.
    for frac in (0.25, 0.50, 0.75):
        rr = int(RADAR_RADIUS * frac)
        draw.ellipse((CENTER_X - rr, CENTER_Y - rr, CENTER_X + rr, CENTER_Y + rr), outline=COLOR_RING_MINOR, width=scaled(1))

    # Crosshairs.
    draw.line((CENTER_X, CENTER_Y - RADAR_RADIUS, CENTER_X, CENTER_Y + RADAR_RADIUS), fill=COLOR_RING_MINOR, width=scaled(1))
    draw.line((CENTER_X - RADAR_RADIUS, CENTER_Y, CENTER_X + RADAR_RADIUS, CENTER_Y), fill=COLOR_RING_MINOR, width=scaled(1))

    # Cardinal labels.
    draw_centered_text(draw, "N", CENTER_X, CENTER_Y - RADAR_RADIUS - scaled(34), FONT_BOLD, COLOR_TEXT)
    draw_centered_text(draw, "S", CENTER_X, CENTER_Y + RADAR_RADIUS + scaled(8), FONT_BOLD, COLOR_TEXT)
    draw.text((CENTER_X + RADAR_RADIUS + scaled(10), CENTER_Y - scaled(16)), "E", fill=COLOR_TEXT, font=FONT_BOLD)
    draw.text((CENTER_X - RADAR_RADIUS - scaled(32), CENTER_Y - scaled(16)), "W", fill=COLOR_TEXT, font=FONT_BOLD)

    # Range label on edge of the outer circle.
    draw.text((CENTER_X + RADAR_RADIUS - scaled(60), CENTER_Y - scaled(16)), f"{RANGE_MI:g}mi", fill=COLOR_TEXT_DIM, font=FONT_SMALL)

    # Own location / center dot.
    draw.ellipse((CENTER_X - scaled(4), CENTER_Y - scaled(4), CENTER_X + scaled(4), CENTER_Y + scaled(4)), fill=COLOR_OWN_SHIP)

    plotted = 0

    for ac in aircraft:
        lat = ac.get("lat")
        lon = ac.get("lon")
        if lat is None or lon is None:
            continue

        distance = haversine_mi(CENTER_LAT, CENTER_LON, lat, lon)
        if distance > RANGE_MI:
            continue

        bearing = bearing_deg(CENTER_LAT, CENTER_LON, lat, lon)
        x, y = polar_to_screen(distance, bearing, RANGE_MI)
        track = get_aircraft_heading(ac)

        draw_aircraft_symbol(draw, x, y, track)

        draw_aircraft_label(
            draw,
            x,
            y,
            get_callsign(ac) or "UNKNOWN",
            get_aircraft_type(ac),
            format_altitude(ac),
        )

        plotted += 1

    draw_sidebar(draw, plotted, len(aircraft), api_status, cache_age_seconds, last_update_time)
    draw_settings_button(draw)
    draw_close_button(img)

    return img, plotted


# -----------------------------
# HDMI OUTPUT
# -----------------------------

def pointer_release(event, screen_size, pygame):
    if event.type == pygame.FINGERUP:
        return event.x * screen_size[0], event.y * screen_size[1]
    if (event.type == pygame.MOUSEBUTTONUP and event.button == 1
            and not getattr(event, "touch", False)):
        return event.pos
    return None


def poll_radar_input(hdmi):
    pygame, screen = hdmi
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            raise KeyboardInterrupt
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_q):
                raise KeyboardInterrupt
            if event.key == pygame.K_s:
                return 0
        position = pointer_release(event, screen.get_size(), pygame)
        if position is not None:
            if hit_rect(position, close_button_rect(*screen.get_size())):
                raise KeyboardInterrupt
            if hit_rect(position, settings_button_rect()):
                return 0
            if COMPACT_LAYOUT:
                if hit_rect(position, (SIDEBAR_X, RADAR_TOP + scaled(130),
                                       SIDEBAR_X + SIDEBAR_W, RADAR_TOP + scaled(176))):
                    return 2
                if hit_rect(position, (SIDEBAR_X, RADAR_TOP + scaled(187),
                                       SIDEBAR_X + SIDEBAR_W, RADAR_TOP + scaled(248))):
                    return 0
    return None


def edit_settings(hdmi, active_field=0):
    pygame, screen = hdmi
    editor = SettingsEditor()
    editor.select(active_field)
    # This screen supplies a keypad; don't let the desktop keyboard cover it.
    pygame.key.stop_text_input()
    clock = pygame.time.Clock()
    dirty, previous_size = True, None
    digits = {getattr(pygame, f"K_{digit}"): str(digit) for digit in range(10)}
    digits.update({getattr(pygame, f"K_KP{digit}"): str(digit) for digit in range(10)})
    digits.update({pygame.K_PERIOD: ".", pygame.K_KP_PERIOD: ".", pygame.K_MINUS: "-",
                   pygame.K_KP_MINUS: "-"})
    while True:
        size = screen.get_size()
        if size != previous_size:
            controls = settings_controls(*size)
            previous_size, dirty = size, True
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                raise KeyboardInterrupt
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False
                if event.key == pygame.K_TAB:
                    editor.select(editor.active + (-1 if event.mod & pygame.KMOD_SHIFT else 1))
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if editor.active < 2:
                        editor.select(editor.active + 1)
                    else:
                        result = editor.save()
                        if result is not None:
                            return result
                elif event.key == pygame.K_a and event.mod & pygame.KMOD_CTRL:
                    editor.selected = True
                elif event.key in (pygame.K_BACKSPACE, pygame.K_DELETE):
                    editor.key("DEL" if event.key == pygame.K_BACKSPACE else "CLR")
                elif not event.mod & (pygame.KMOD_CTRL | pygame.KMOD_ALT):
                    character = getattr(event, "unicode", "")
                    editor.insert(character if character in "0123456789.-" and character
                                  else digits.get(event.key, ""))
                dirty = True
            position = pointer_release(event, size, pygame)
            if position is not None:
                if hit_rect(position, close_button_rect(*size)):
                    raise KeyboardInterrupt
                if hit_rect(position, controls["cancel"]):
                    return False
                if hit_rect(position, controls["save"]):
                    result = editor.save()
                    if result is not None:
                        return result
                for index, rectangle in enumerate(controls["fields"]):
                    if hit_rect(position, rectangle):
                        editor.select(index)
                for label, rectangle in controls["keys"]:
                    if hit_rect(position, rectangle):
                        editor.key(label)
                dirty = True
        if dirty:
            show_on_hdmi(draw_settings_form(editor, *size), hdmi)
            dirty = False
        clock.tick(30)


def init_hdmi_display():
    # Let `python3 radar.py --display hdmi` work from SSH without prefixing DISPLAY=:0.
    os.environ.setdefault("DISPLAY", ":0")

    if "XAUTHORITY" not in os.environ:
        xauthority = os.path.join(os.path.expanduser("~"), ".Xauthority")
        if os.path.exists(xauthority):
            os.environ["XAUTHORITY"] = xauthority

    try:
        import pygame
    except ImportError as exc:
        raise SystemExit("pygame is required. Install it with: sudo apt install python3-pygame") from exc

    pygame.init()
    pygame.display.set_caption("Plane Radar Pi")
    pygame.mouse.set_visible(True)
    pygame.key.stop_text_input()
    pygame.key.set_repeat(350, 60)

    if ARGS.windowed:
        screen = pygame.display.set_mode(ARGS.size or (480, 320), pygame.RESIZABLE)
    else:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)

    return pygame, screen


def show_on_hdmi(img, hdmi):
    pygame, screen = hdmi

    screen_width, screen_height = screen.get_size()

    # If a window was resized, reconfigure and caller will draw correct size on next loop.
    if img.size != (screen_width, screen_height):
        surface = pygame.image.fromstring(img.convert("RGB").tobytes(), img.size, "RGB")
        surface = pygame.transform.smoothscale(surface, (screen_width, screen_height))
    else:
        surface = pygame.image.fromstring(img.convert("RGB").tobytes(), img.size, "RGB")

    screen.blit(surface, (0, 0))
    pygame.display.flip()


def save_preview_image(img):
    if not SAVE_PREVIEW:
        return

    preview_dir = os.path.dirname(PREVIEW_FILE)
    if preview_dir:
        os.makedirs(preview_dir, exist_ok=True)

    img.save(PREVIEW_FILE)


def desktop_value(value):
    """Escape a string value for a freedesktop .desktop file."""
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def desktop_argument(value):
    # Exec quoting happens after string-value unescaping; % is a field-code escape.
    quoted = "".join("\\" + character if character in '\\"`$' else character for character in str(value))
    return desktop_value('"' + quoted.replace("%", "%%") + '"')


def install_desktop_launcher():
    """Install only this user's launcher/icon; leave the app and config in place."""
    if sys.platform != "linux":
        raise SystemExit("Run --install-launcher on the Raspberry Pi, not on the Windows laptop.")
    home = os.path.expanduser("~")
    desktop = os.path.join(home, "Desktop")
    try:
        result = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True,
                                text=True, check=True, timeout=5)
        if os.path.isabs(result.stdout.strip()):
            desktop = result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
    if not os.path.isabs(data_home):
        data_home = os.path.join(home, ".local", "share")
    applications = os.path.join(data_home, "applications")
    icons = os.path.join(data_home, "icons")
    for directory in (desktop, applications, icons):
        os.makedirs(directory, exist_ok=True)

    icon_path = os.path.join(icons, "flight-radar.png")
    icon = Image.new("RGB", (128, 128), (1, 7, 3))
    draw = ImageDraw.Draw(icon)
    for radius in (18, 36, 54):
        draw.ellipse((64 - radius, 64 - radius, 64 + radius, 64 + radius), outline=(33, 130, 66), width=2)
    draw.line((10, 64, 118, 64), fill=(13, 57, 30), width=2)
    draw.line((64, 10, 64, 118), fill=(13, 57, 30), width=2)
    for x, y in ((64, 64), (86, 31), (37, 87)):
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(103, 246, 141))
    icon.save(icon_path, format="PNG")

    script = os.path.abspath(__file__)
    entry = ("[Desktop Entry]\nType=Application\nName=Flight Radar\n"
             "Comment=Live aircraft radar\n"
             f"Exec={desktop_argument(sys.executable)} {desktop_argument(script)}\n"
             f"Path={desktop_value(os.path.dirname(script))}\nIcon={desktop_value(icon_path)}\n"
             "Terminal=false\nCategories=Utility;\nStartupNotify=false\n")
    for destination in (os.path.join(applications, "flight-radar.desktop"),
                        os.path.join(desktop, "Flight Radar.desktop")):
        with open(destination, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(entry)
        os.chmod(destination, 0o755)
        print(f"Installed launcher: {destination}")
    print("Double-click or double-tap Flight Radar on the Pi desktop to launch fullscreen.")


# -----------------------------
# MAIN LOOP
# -----------------------------

def demo_aircraft():
    """Deterministic simulated traffic for offline layout previews."""
    samples = ((0.20, 190), (0.40, 278), (0.55, 25), (0.62, 30),
               (0.70, 36), (0.80, 5), (0.90, 140))
    aircraft = []
    latitude, longitude = math.radians(CENTER_LAT), math.radians(CENTER_LON)
    for index, (fraction, direction) in enumerate(samples):
        distance = max(0, RANGE_MI) * fraction / 3958.8
        bearing = math.radians(direction)
        lat = math.asin(math.sin(latitude) * math.cos(distance)
                        + math.cos(latitude) * math.sin(distance) * math.cos(bearing))
        lon = longitude + math.atan2(math.sin(bearing) * math.sin(distance) * math.cos(latitude),
                                     math.cos(distance) - math.sin(latitude) * math.sin(lat))
        aircraft.append({"hex": f"{index + 1:06x}", "flight": f"DEMO{index + 1:02d}",
                         "lat": math.degrees(lat), "lon": (math.degrees(lon) + 180) % 360 - 180,
                         "alt_baro": 3000 + index * 4000, "track": (direction + 100) % 360,
                         "t": "SIM"})
    return aircraft


def main():
    if ARGS.install_launcher:
        install_desktop_launcher()
        return
    if ARGS.preview:
        configure_layout(*(ARGS.size or (480, 320)))
        _LOCAL_IP_CACHE.update(value="unknown", time=time.time())
        img, plotted = draw_radar(demo_aircraft(), api_status="demo")
        destination = os.path.abspath(ARGS.preview)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        img.save(destination, format="PNG")
        print(f"Saved offline preview: {destination} | {WIDTH}x{HEIGHT} | {plotted} simulated aircraft")
        return

    print("Starting Plane Radar Pi...")
    print(f"Center: {CENTER_LAT}, {CENTER_LON}")
    print(f"Range: {RANGE_MI} mi")
    print(f"Screen refresh: {REFRESH_SECONDS}s")
    print(f"Requested API poll interval: {REQUESTED_API_POLL_SECONDS}s")
    print(f"Minimum API poll interval: {MINIMUM_API_POLL_SECONDS}s")
    print(f"Effective API poll interval: {API_POLL_SECONDS}s")
    print(f"Max API backoff: {MAX_BACKOFF_SECONDS}s")
    print(f"Aircraft cache: {CACHE_FILE}")
    print(f"Desktop DISPLAY: {os.environ.get('DISPLAY', ':0')}")
    print("Tap X at the top left, or press Esc or q, to quit the radar.")

    hdmi = init_hdmi_display()
    pygame, screen = hdmi
    screen_width, screen_height = screen.get_size()
    configure_layout(screen_width, screen_height)
    print(f"Desktop screen: {screen_width}x{screen_height}")
    print(f"Radar area: {RADAR_SIZE}x{RADAR_SIZE} | Sidebar: {SIDEBAR_W}px wide")

    feed = AircraftFeed()
    clock = pygame.time.Clock()
    next_redraw = 0.0
    try:
        while True:
            current_size = screen.get_size()
            if current_size != (WIDTH, HEIGHT):
                configure_layout(*current_size)
                next_redraw = 0.0
            field = poll_radar_input(hdmi)
            if field is not None:
                edit_settings(hdmi, field)
                configure_layout(*screen.get_size())
                next_redraw = 0.0
            feed.tick()
            now = time.monotonic()
            if now >= next_redraw:
                aircraft, status, age, fetched_at = feed.snapshot()
                img, plotted = draw_radar(aircraft, status, age, fetched_at)
                save_preview_image(img)
                show_on_hdmi(img, hdmi)
                next_redraw = now + REFRESH_SECONDS
                print(f"Plotted targets: {plotted} | feed: {status}")
            clock.tick(30)
    finally:
        feed.close()
        pygame.quit()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
