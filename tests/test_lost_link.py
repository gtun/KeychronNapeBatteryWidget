import os
import sys
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("PyQt6.QtWidgets", exc_type=ImportError)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import nape_widget  # noqa: E402
from nape_battery import BatteryReading, Connection, Status  # noqa: E402
from nape_widget import NapeTrayIcon, format_when, load_last_reading  # noqa: E402
from PyQt6.QtCore import QSettings  # noqa: E402


class FakeTimer:
    def __init__(self, ms):
        self.ms, self.changes = ms, 0

    def interval(self):
        return self.ms

    def setInterval(self, ms):
        self.ms = ms
        self.changes += 1


@pytest.fixture
def settings(tmp_path):
    return QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)


def make_tray(settings, interval_ms=300_000):
    tray = SimpleNamespace(settings=settings, last_ok=None, interval_ms=interval_ms, timer=FakeTimer(interval_ms),
                           bridge=SimpleNamespace(publish=lambda *a: None), notify_if_low=lambda r: None,
                           render=lambda: None, draw_screen_if_needed=lambda: None)
    tray.schedule_next_read = lambda: NapeTrayIcon.schedule_next_read(tray)
    return tray


def poll(tray, monkeypatch, reading):
    monkeypatch.setattr(nape_widget, "read_battery", lambda: reading)
    NapeTrayIcon.update_status(tray)


OK = BatteryReading(Status.OK, Connection.WIRELESS, 42, False)


@pytest.mark.parametrize("status", [Status.ASLEEP, Status.NOT_FOUND])
def test_retries_quickly_without_a_link_then_slows_down(settings, monkeypatch, status):
    tray = make_tray(settings)
    poll(tray, monkeypatch, BatteryReading(status))
    poll(tray, monkeypatch, BatteryReading(status))
    assert (tray.timer.ms, tray.timer.changes) == (30_000, 1)
    poll(tray, monkeypatch, OK)
    assert tray.timer.ms == 300_000


def test_retry_never_slows_a_shorter_interval(settings, monkeypatch):
    tray = make_tray(settings, interval_ms=10_000)
    poll(tray, monkeypatch, BatteryReading(Status.ASLEEP))
    assert tray.timer.ms == 10_000


def test_last_reading_survives_a_restart_and_a_lost_link(settings, monkeypatch):
    tray = make_tray(settings)
    poll(tray, monkeypatch, OK)
    poll(tray, monkeypatch, BatteryReading(Status.ASLEEP))
    settings.sync()
    reading, when = load_last_reading(QSettings(settings.fileName(), QSettings.Format.IniFormat))
    assert reading.percent == 42
    assert abs(when - time.time()) < 5


@pytest.mark.parametrize("saved", [None, "", "42", "x,1", "200,1", "42,nan", "42,1e30"])
def test_bad_saved_reading_is_ignored(settings, saved):
    if saved is not None:
        settings.setValue("last_reading", saved)
    assert load_last_reading(settings) is None


def test_format_when_adds_the_date_only_for_other_days():
    now = time.time()
    assert format_when(now) == time.strftime("%H:%M", time.localtime(now))
    assert format_when(now - 3 * 86400) == time.strftime("%Y-%m-%d %H:%M", time.localtime(now - 3 * 86400))
