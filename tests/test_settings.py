import configparser
from concurrent.futures import Future
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("radar", ROOT / "radar.py")
radar = importlib.util.module_from_spec(spec)
with patch.object(sys, "argv", ["radar.py"]):
    spec.loader.exec_module(radar)


class FakeExecutor:
    def __init__(self):
        self.calls = []
        self.closed = False

    def submit(self, function, *args):
        future = Future()
        self.calls.append((args, future))
        return future

    def shutdown(self, **kwargs):
        self.closed = True


class ConfigFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = Path(self.temp.name) / "config.ini"
        self.config.write_text(
            "[radar]\ncenter_lat=30.724139\ncenter_lon=-87.021833\nrange_mi=50\n"
            "api_poll_seconds=1\nminimum_api_poll_seconds=1\ncache_file=/tmp/test-cache.json\n"
            "[display]\nshow_heading_lines=true\npreview_file=/tmp/preview.png\n"
            "[custom]\nliteral=100% retained\n", encoding="utf-8")
        replacements = patch.multiple(
            radar, CONFIG_PATH=str(self.config), CACHE_FILE=str(Path(self.temp.name) / "cache.json"),
            CENTER_LAT=30.724139, CENTER_LON=-87.021833, RANGE_MI=50.0,
            APP_CONFIG=dict(radar.APP_CONFIG))
        replacements.start()
        self.addCleanup(replacements.stop)


class SettingsTests(ConfigFixture):
    def test_valid_boundaries_and_decimal_range(self):
        self.assertEqual(radar.validate_radar_settings("-90", "180", "0.1"), (-90, 180, .1))
        self.assertEqual(radar.validate_radar_settings("90", "-180", "250"), (90, -180, 250))

    def test_invalid_settings_never_write_or_change_active_values(self):
        original = self.config.read_bytes()
        cases = (("", 0, 10), ("NaN", 0, 10), (91, 0, 10), (0, -181, 10),
                 (0, "inf", 10), (0, 0, 0), (0, 0, -1), (0, 0, 251))
        for values in cases:
            with self.subTest(values=values), self.assertRaises(radar.SettingsValidationError):
                radar.apply_radar_settings(*values)
            self.assertEqual(self.config.read_bytes(), original)
            self.assertEqual(radar.current_radar_settings(), (30.724139, -87.021833, 50))

    def test_save_survives_reload_and_preserves_unrelated_options(self):
        self.assertTrue(radar.apply_radar_settings(12.345678, -56.789012, 25.5))
        saved = configparser.ConfigParser(interpolation=None)
        saved.read(self.config)
        self.assertEqual(saved.getfloat("radar", "center_lat"), 12.345678)
        self.assertEqual(saved.getfloat("radar", "center_lon"), -56.789012)
        self.assertEqual(saved.getfloat("radar", "range_mi"), 25.5)
        self.assertEqual(saved.get("radar", "api_poll_seconds"), "1")
        self.assertEqual(saved.get("display", "preview_file"), "/tmp/preview.png")
        self.assertEqual(saved.get("custom", "literal"), "100% retained")
        self.assertEqual(radar.load_config()["range_mi"], 25.5)

    def test_failed_atomic_replace_keeps_file_and_active_settings(self):
        original = self.config.read_bytes()
        with patch.object(radar.os, "replace", side_effect=PermissionError("read only")):
            with self.assertRaises(PermissionError):
                radar.apply_radar_settings(1, 2, 10)
        self.assertEqual(self.config.read_bytes(), original)
        self.assertEqual(radar.current_radar_settings(), (30.724139, -87.021833, 50))
        self.assertEqual([file.name for file in Path(self.temp.name).iterdir()], ["config.ini"])

    def test_editor_numeric_entry_and_errors(self):
        editor = radar.SettingsEditor()
        editor.insert("12.34")
        editor.key("NEXT")
        editor.insert("56.78")
        editor.key("+/-")
        editor.key("NEXT")
        editor.insert("25")
        self.assertEqual(editor.values, ["12.34", "-56.78", "25"])
        editor.key("CLR")
        self.assertIsNone(editor.save())
        self.assertIn("range", editor.error.lower())
        editor.insert("25")
        self.assertTrue(editor.save())
        self.assertEqual(radar.current_radar_settings(), (12.34, -56.78, 25))

    def test_unchanged_save_does_not_rewrite_file(self):
        original = self.config.read_bytes()
        self.assertFalse(radar.SettingsEditor().save())
        self.assertEqual(self.config.read_bytes(), original)

    def test_cache_is_rejected_for_different_center_or_range(self):
        aircraft = [{"hex": "123456", "lat": 30.8, "lon": -87}]
        radar.save_aircraft_cache(aircraft, 100)
        self.assertEqual(radar.load_aircraft_cache(), (aircraft, 100))
        radar.apply_radar_settings(1, 2, 25)
        self.assertEqual(radar.load_aircraft_cache(), ([], None))
        Path(radar.CACHE_FILE).write_text(json.dumps({"aircraft": aircraft, "fetched_at": 100}))
        self.assertEqual(radar.load_aircraft_cache(), ([], None))

    def test_inflight_old_location_result_is_discarded(self):
        executor = FakeExecutor()
        with patch.object(radar, "save_aircraft_cache") as cache:
            feed = radar.AircraftFeed(executor)
            feed.tick(now=0, wall_time=100)
            feed.tick(now=.1, wall_time=100)
            self.assertEqual(len(executor.calls), 1)
            self.assertEqual(executor.calls[0][0], (30.724139, -87.021833, 50))
            radar.apply_radar_settings(1, 2, 25)
            executor.calls[0][1].set_result({"ok": True, "aircraft": [{"flight": "OLD"}]})
            feed.tick(now=1.1, wall_time=102)
            self.assertEqual(feed.snapshot(102), ([], "waiting", None, None))
            cache.assert_not_called()
            self.assertEqual(executor.calls[1][0], (1, 2, 25))
            executor.calls[1][1].set_result({"ok": True, "aircraft": [{"flight": "NEW"}], "fetched_at": 102})
            feed.tick(now=1.2, wall_time=103)
            self.assertEqual(feed.snapshot(103), ([{"flight": "NEW"}], "live", 1, 102))
            feed.close()

    def test_settings_change_does_not_bypass_rate_limit_cooldown(self):
        executor = FakeExecutor()
        feed = radar.AircraftFeed(executor)
        feed.tick(now=0, wall_time=100)
        executor.calls[0][1].set_result({"ok": False, "message": "429", "retry_after": 20})
        feed.tick(now=.1, wall_time=100)
        radar.apply_radar_settings(1, 2, 25)
        feed.tick(now=2, wall_time=102)
        self.assertEqual(len(executor.calls), 1)
        feed.tick(now=20.1, wall_time=121)
        self.assertEqual(len(executor.calls), 2)
        feed.close()

    def test_request_uses_captured_coordinates_and_nautical_miles(self):
        import requests
        response = Mock(status_code=200)
        response.json.return_value = {"ac": []}
        with patch.object(requests, "get", return_value=response) as get:
            self.assertTrue(radar.fetch_aircraft(10, -20, 50)["ok"])
        self.assertEqual(get.call_args.args[0], "https://opendata.adsb.fi/api/v3/lat/10/lon/-20/dist/44")
        self.assertEqual(get.call_args.kwargs["timeout"], 8)


class InputTests(ConfigFixture):
    def setUp(self):
        super().setUp()
        pygame.init()
        self.addCleanup(pygame.quit)
        self.screen = pygame.display.set_mode((480, 320))
        radar.configure_layout(480, 320)
        self.hdmi = pygame, self.screen

    def touch(self, rectangle):
        x, y = (rectangle[0] + rectangle[2]) / 2, (rectangle[1] + rectangle[3]) / 2
        return pygame.event.Event(pygame.FINGERUP, x=x / 480, y=y / 320, finger_id=0, touch_id=0)

    def test_touch_keypad_can_save_all_three_fields(self):
        controls = radar.settings_controls(480, 320)
        keys = dict(controls["keys"])
        events = []
        for index, sequence in enumerate((("1", "2", ".", "3", "4"),
                                           ("5", "6", ".", "7", "8", "+/-"), ("2", "5"))):
            events.append(self.touch(controls["fields"][index]))
            events.extend(self.touch(keys[label]) for label in sequence)
        with patch.object(pygame.event, "get", side_effect=[events, [self.touch(controls["save"])]]):
            self.assertTrue(radar.edit_settings(self.hdmi))
        self.assertEqual(radar.current_radar_settings(), (12.34, -56.78, 25))

    def test_keyboard_edit_works_when_unicode_text_input_is_disabled(self):
        key = lambda code, mod=0: pygame.event.Event(pygame.KEYDOWN, key=code, mod=mod, unicode="")
        events = [key(pygame.K_1), key(pygame.K_2), key(pygame.K_TAB),
                  key(pygame.K_MINUS), key(pygame.K_3), key(pygame.K_TAB),
                  key(pygame.K_2), key(pygame.K_5)]
        with patch.object(pygame.event, "get", side_effect=[events, [key(pygame.K_RETURN)]]):
            self.assertTrue(radar.edit_settings(self.hdmi))
        self.assertEqual(radar.current_radar_settings(), (12, -3, 25))

    def test_cancel_discards_draft(self):
        controls = radar.settings_controls(480, 320)
        original = self.config.read_bytes()
        keys = dict(controls["keys"])
        with patch.object(pygame.event, "get", return_value=[self.touch(keys["1"]), self.touch(controls["cancel"])]):
            self.assertFalse(radar.edit_settings(self.hdmi))
        self.assertEqual(self.config.read_bytes(), original)

    def test_touch_and_mouse_open_settings_without_double_touch(self):
        rectangle = radar.settings_button_rect()
        with patch.object(pygame.event, "get", return_value=[self.touch(rectangle)]):
            self.assertEqual(radar.poll_radar_input(self.hdmi), 0)
        synthetic_mouse = pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(350, 280), button=1, touch=True)
        self.assertIsNone(radar.pointer_release(synthetic_mouse, (480, 320), pygame))
        mouse = pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(350, 280), button=1, touch=False)
        with patch.object(pygame.event, "get", return_value=[mouse]):
            self.assertEqual(radar.poll_radar_input(self.hdmi), 0)
        range_touch = self.touch((radar.SIDEBAR_X, 136, 472, 170))
        with patch.object(pygame.event, "get", return_value=[range_touch]):
            self.assertEqual(radar.poll_radar_input(self.hdmi), 2)

    def test_main_processes_settings_and_quit_with_request_still_pending(self):
        executor = FakeExecutor()
        feed = radar.AircraftFeed(executor)
        events = [[], [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_s, mod=0, unicode="s")],
                  [], [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="")],
                  [pygame.event.Event(pygame.QUIT)]]
        with patch.object(radar, "AircraftFeed", return_value=feed), \
                patch.object(radar, "init_hdmi_display", return_value=self.hdmi), \
                patch.object(pygame.event, "get", side_effect=events):
            with self.assertRaises(KeyboardInterrupt):
                radar.main()
        self.assertTrue(executor.closed)
        self.assertEqual(len(executor.calls), 1)
        self.assertFalse(executor.calls[0][1].done())


if __name__ == "__main__":
    unittest.main()
