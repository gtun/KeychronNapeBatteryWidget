import os
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("PyQt6.QtWidgets", exc_type=ImportError)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import nape_widget  # noqa: E402
import vanguard_screen  # noqa: E402
from nape_battery import Status  # noqa: E402
from nape_widget import NapeTrayIcon  # noqa: E402


class FakeSettings(dict):
    def value(self, key, default=None, type=None):
        return self.get(key, default)

    def setValue(self, key, value):
        self[key] = value

    def remove(self, key):
        self.pop(key, None)

    contains = dict.__contains__


class FakeScreen:
    def __init__(self, writes, fail):
        self.writes, self.fail = writes, fail

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def replace_image(self, image_id, pixels):
        if self.fail:
            raise OSError("unplugged")
        self.writes.append(image_id)


@pytest.fixture
def make_tray(monkeypatch):
    monkeypatch.setattr(nape_widget, "draw_screen", lambda *args: None)
    monkeypatch.setattr(nape_widget, "rgb565_bytes", lambda image: b"")

    def make(status=Status.OK, enabled=True, fail=False):
        writes, messages = [], []
        monkeypatch.setattr(vanguard_screen.VanguardScreen, "open",
                            classmethod(lambda cls: FakeScreen(writes, fail)))
        tray = SimpleNamespace(
            writes=writes, messages=messages,
            settings=FakeSettings({"screen/last": "93,0", "screen/image": 0x6D9F}),
            screen_action=SimpleNamespace(isChecked=lambda: enabled),
            reading=SimpleNamespace(status=status, percent=95, charging=False, connection=None),
            showMessage=lambda *args: messages.append(args),
        )
        tray.update_status = lambda: NapeTrayIcon.draw_screen_if_needed(tray)
        return tray

    return make


def test_normal_update_skips_a_small_change(make_tray):
    tray = make_tray()
    tray.update_status()
    assert tray.writes == []


def test_refresh_now_draws_a_small_change_once(make_tray):
    tray = make_tray()
    NapeTrayIcon.refresh_now(tray)
    tray.update_status()
    assert tray.writes == [0x6D9F]
    assert tray.settings["screen/last"] == "95,0"
    assert tray.messages == []


def test_refresh_now_reports_a_failed_draw(make_tray):
    tray = make_tray(fail=True)
    NapeTrayIcon.refresh_now(tray)
    assert len(tray.messages) == 1


def test_refresh_now_while_asleep_draws_at_the_next_reading(make_tray):
    tray = make_tray(status=next(s for s in Status if s is not Status.OK))
    NapeTrayIcon.refresh_now(tray)
    assert tray.writes == [] and tray.messages == []
    tray.reading.status = Status.OK
    tray.update_status()
    assert tray.writes == [0x6D9F]


def test_refresh_now_leaves_the_keyboard_alone_when_drawing_is_off(make_tray):
    tray = make_tray(enabled=False)
    NapeTrayIcon.refresh_now(tray)
    assert tray.writes == [] and tray.messages == []
