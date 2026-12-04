import os
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("PyQt6.QtWidgets", exc_type=ImportError)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import nape_widget  # noqa: E402
from nape_widget import APP_NAME, Autostart  # noqa: E402

COMMAND = r'"C:\Apps\Nape.exe"'


class FakeKey(dict):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def registry(monkeypatch):
    keys = {Autostart.RUN_KEY: FakeKey(), Autostart.APPROVED_KEY: FakeKey()}

    def query(key, name):
        if name not in key:
            raise FileNotFoundError(name)
        return key[name], 1

    def delete(key, name):
        if name not in key:
            raise FileNotFoundError(name)
        del key[name]

    monkeypatch.setitem(sys.modules, "winreg", SimpleNamespace(
        HKEY_CURRENT_USER=0, KEY_SET_VALUE=2, REG_SZ=1,
        OpenKey=lambda root, path, *args: keys[path],
        QueryValueEx=query, DeleteValue=delete,
        SetValueEx=lambda key, name, reserved, kind, value: key.__setitem__(name, value),
    ))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(nape_widget, "launch_command", lambda: COMMAND)
    return keys


def test_no_entry_is_off(registry):
    assert not Autostart.enabled()


def test_entry_for_another_exe_is_off(registry):
    registry[Autostart.RUN_KEY][APP_NAME] = r'"C:\Apps\Old.exe"'
    assert not Autostart.enabled()


@pytest.mark.parametrize("first_byte, expected", [(2, True), (3, False)])
def test_windows_startup_switch(registry, first_byte, expected):
    registry[Autostart.RUN_KEY][APP_NAME] = COMMAND.upper()
    registry[Autostart.APPROVED_KEY][APP_NAME] = bytes([first_byte]) + bytes(11)
    assert Autostart.enabled() is expected


def test_enabling_repairs_a_stale_disabled_entry(registry):
    registry[Autostart.RUN_KEY][APP_NAME] = r'"C:\Apps\Old.exe"'
    registry[Autostart.APPROVED_KEY][APP_NAME] = bytes([3]) + bytes(11)
    Autostart.set(True)
    assert Autostart.enabled()
    Autostart.set(False)
    assert not Autostart.enabled()
