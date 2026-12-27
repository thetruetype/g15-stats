"""Run with: python3 -m unittest discover tests"""
import importlib.machinery
import importlib.util
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
sys.path.insert(0, ROOT)
loader = importlib.machinery.SourceFileLoader("g15_stats", os.path.join(ROOT, "g15-stats"))
g15 = importlib.util.module_from_spec(importlib.util.spec_from_loader("g15_stats", loader))
loader.exec_module(g15)

IDLE = bytes([2] + [0] * 8)


def report(button):
    data = bytearray(IDLE)
    data[8 if button == 0 else button + 1] |= 0x80
    return bytes(data)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.config_path = os.path.join(self.dir.name, "g15-stats.conf")
        patcher = mock.patch.object(g15, "log")
        self.log = patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, path, text):
        path = os.path.join(self.dir.name, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def app(self, settings="language = en\n"):
        self.write("g15-stats.conf", settings)
        return g15.App(g15.Config(self.config_path))


class PictureTest(Base):
    def test_report_layout(self):
        canvas = g15.Canvas()
        canvas.px[0][0] = canvas.px[9][1] = canvas.px[42][159] = 1
        data = canvas.report()
        self.assertEqual(len(data), 992)
        self.assertEqual(data[0], 3)
        self.assertEqual({i: v for i, v in enumerate(data) if i and v},
                         {32: 1, 32 + 161: 2, 32 + 5 * 160 + 159: 4})

    def test_text_outside_the_display(self):
        canvas = g15.Canvas()
        canvas.text(-9, 0, "åÖ→漢 x" * 20)
        self.assertTrue(all(len(row) == g15.WIDTH for row in canvas.px))

    def test_labels_fit(self):
        for language in ("en", "sv"):
            config = g15.Config(self.write("c", f"language = {language}\n"))
            for text in g15.WEATHER.values():
                self.assertLessEqual(g15.text_width(config.tr(text), g15.g15_fonts.SMALL), 65)
            for text in ("Net", "Pause", "Resume", "Stop"):
                self.assertLessEqual(g15.text_width(config.tr(text), g15.g15_fonts.SMALL), 40)


class ConfigTest(Base):
    def test_defaults_and_reload(self):
        config = g15.Config(self.config_path)
        self.assertEqual(config.items("pages"), ["system", "music", "clock"])
        self.write("g15-stats.conf", "# note\nLocation = Malmö\npomodoro = x\nbreak=7\nbad line\nsound = no\n")
        self.assertTrue(config.reload())
        self.assertFalse(config.reload())
        self.assertEqual(config["location"], "Malmö")
        self.assertEqual((config.minutes("pomodoro"), config.minutes("break")), (25, 7))
        self.assertFalse(config.sound)

    def test_sound_volume(self):
        for text, linear in (("50", "0.1250"), ("100 %", "1.0000"), ("900", "1.0000"), ("x", "0.1250")):
            config = g15.Config(self.write("c", f"sound_volume = {text}\n"))
            with mock.patch.object(g15, "run_command", return_value="") as run:
                self.assertTrue(g15.play_sound(config.sound_volume))
            self.assertEqual(run.call_args.args[1], f"--volume={linear}")

    def test_example_matches_defaults(self):
        config = g15.Config(os.path.join(ROOT, "g15-stats.conf.example"))
        self.assertEqual(config.values, g15.DEFAULTS)
        self.log.assert_not_called()

    def test_pages_change_while_running(self):
        app = self.app("pages = clock, nonsense, system\n")
        self.assertEqual((app.names, app.current), (["clock", "system"], "clock"))
        self.write("g15-stats.conf", "pages = music\n")
        app.next_reload = 0
        app.update()
        self.assertEqual((app.names, app.current), (["music"], "music"))


class ButtonTest(Base):
    def test_reports(self):
        for button in range(5):
            self.assertEqual(g15.parse_buttons(report(button)), {button})
        self.assertEqual(g15.parse_buttons(IDLE), set())
        self.assertEqual(g15.parse_buttons(bytes([2, 0, 0x80, 0, 0])), {0})
        self.assertEqual(g15.parse_buttons(bytes([2, 0, 0x12, 0, 0])), {1, 4})
        self.assertIsNone(g15.parse_buttons(b"\x01\x00"))

    def test_round_button_changes_page(self):
        app = self.app()
        seen = []
        for _ in range(3):
            app.buttons({0})
            app.buttons({0})  # still down
            app.buttons(set())
            seen.append(app.current)
        self.assertEqual(seen, ["music", "clock", "system"])

    def test_menu_on_every_system_view(self):
        app = self.app()
        for button in range(1, 5):
            app.buttons({button})
            app.buttons(set())
            rows = app.draw().px[35:43]
            for column in range(4):
                filled = all(row[40 * column] for row in rows)
                self.assertEqual(filled, column == button - 1)

    def test_device_loop(self):
        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        display = g15.Display()
        display.fd = ours.detach()
        app = self.app()

        def user():
            theirs.recv(2000)
            theirs.send(report(3))
            theirs.send(IDLE)
            time.sleep(0.4)
            theirs.close()  # unplugged

        thread = threading.Thread(target=user)
        thread.start()
        with mock.patch.object(g15, "find_device", return_value=None), \
                mock.patch.object(app, "update", side_effect=[None] * 5 + [KeyboardInterrupt]):
            g15.run(app, display)
        thread.join()
        self.assertEqual(app.all_pages["system"].view, 2)
        self.assertIsNone(display.fd)


class TimerTest(Base):
    def test_countdown(self):
        now = [1000.0]
        with mock.patch.object(g15, "boot_time", lambda: now[0]):
            timer = g15.Timer()
            timer.add_minute()
            timer.add_minute()
            now[0] += 30
            timer.toggle()
            now[0] += 500
            self.assertEqual(timer.left(), 90)
            self.assertFalse(timer.expired())
            timer.toggle()
            now[0] += 90
            self.assertTrue(timer.expired())

    def test_pomodoro_alarm(self):
        now = [1000.0]
        with mock.patch.object(g15, "boot_time", lambda: now[0]):
            app = self.app("sound = no\npomodoro = 1\nbreak = 2\n")
            clock = app.clock
            clock.press(0)
            now[0] += 61
            app.update()
            self.assertEqual((app.current, clock.timer.name), ("clock", "Break"))
            self.assertTrue(clock.alarming)
            app.buttons({4})  # silences only
            self.assertFalse(clock.alarming)
            self.assertEqual(clock.timer.left(), 120)
            now[0] += 121
            app.update()
            self.assertIsNone(clock.timer.name)

    def test_hold_adds_minutes(self):
        app = self.app()
        app.current = "clock"
        app.buttons({2})
        app.held[2] -= 1
        app.update()
        app.update()
        self.assertAlmostEqual(app.clock.timer.left(), 180, delta=1)


class WeatherTest(Base):
    def wait(self, condition):
        end = time.monotonic() + 5
        while not condition() and time.monotonic() < end:
            time.sleep(0.01)
        self.assertTrue(condition())

    def test_fetch_and_unknown_place(self):
        def get(url, **query):
            if "geocoding" in url:
                return {} if query["name"] == "Nowhere" else {
                    "results": [{"name": "Umeå", "latitude": 63.8, "longitude": 20.3}]}
            return {"current": {"temperature_2m": -11.6, "weather_code": 71}}

        with mock.patch.object(g15.Weather, "get", side_effect=get):
            config = g15.Config(self.write("g15-stats.conf", "location = Umeå\n"))
            weather = g15.Weather(config)
            self.wait(lambda: weather.text)
            self.assertEqual(weather.text, ("-12°C", "Light snow", "Umeå"))
            self.write("g15-stats.conf", "location = Nowhere\n")
            config.reload()
            weather.wake.set()
            self.wait(lambda: weather.error)
            self.assertEqual((weather.text, weather.error), (None, "Place not found"))


class MeasurementTest(Base):
    def test_gpu(self):
        for name, vram, busy, temp in (("a", 1, 3, 40000), ("b", 9, 77, 61000)):
            for file, value in (("vendor", "0x1002"), ("class", "0x030000"), ("mem_info_vram_total", vram),
                                ("gpu_busy_percent", busy), ("hwmon/hwmon3/name", "amdgpu"),
                                ("hwmon/hwmon3/temp1_input", temp)):
                self.write(f"pci/{name}/{file}", f"{value}\n")
        gpu = g15.find_gpu(f"{self.dir.name}/pci")
        self.assertEqual((gpu.percent(), gpu.temperature()), (77, 61))
        self.write("pci/c/vendor", "0x10de\n")
        self.write("pci/c/class", "0x030000\n")
        self.assertIsInstance(g15.find_gpu(f"{self.dir.name}/pci"), g15.Nvidia)

    def test_network_interface(self):
        head = "Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT\n"
        path = self.write("route", head + "wlan0 00000000 0101A8C0 0003 0 0 600 00000000 0 0 0\n"
                          "enp5s0 00000000 0101A8C0 0003 0 0 100 00000000 0 0 0\n"
                          "enp5s0 0001A8C0 00000000 0001 0 0 100 00FFFFFF 0 0 0\n")
        self.assertEqual(g15.network_interface(path), "enp5s0")
        self.assertIsNone(g15.network_interface(self.write("route2", head)))

    def test_disks(self):
        path = self.write("mounts", "/dev/nvme0n1p2 /home btrfs rw 0 0\n/dev/nvme0n1p2 / btrfs rw 0 0\n"
                          "/dev/nvme0n1p1 /boot vfat rw 0 0\ntmpfs /tmp tmpfs rw 0 0\n"
                          "/dev/sda1 /mnt/my\\040games ext4 rw 0 0\n")
        self.assertEqual(g15.find_disks(path), ["/", "/mnt/my games"])

    def test_find_device(self):
        for i, (product, descriptor) in enumerate((("C221", "\x05\x01"), ("C222", "\x03"), ("C222", "\x7f"))):
            self.write(f"hidraw/hidraw{i}/device/uevent", f"HID_ID=0003:0000046D:0000{product}\n")
            self.write(f"hidraw/hidraw{i}/device/report_descriptor", descriptor)
        with open(f"{self.dir.name}/hidraw/hidraw2/device/report_descriptor", "wb") as f:
            f.write(b"\x85\x02\x85\x03")
        self.assertEqual(g15.find_device(f"{self.dir.name}/hidraw"), ("/dev/hidraw2", "G15 v1"))


if __name__ == "__main__":
    unittest.main()
