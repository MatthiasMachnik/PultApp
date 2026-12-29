import ipaddress
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PySide6.QtCore import QEvent, QSettings
from PySide6.QtWidgets import QApplication

from pultapp.settings import AppSettings
from tests.simulated_x32 import SimulatedX32


def _only_loopback(event, args):
    """Sperrt jeden Netzwerkverkehr zu anderen Geräten, also auch zum echten Pult."""
    if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
        address = args[1]
        if isinstance(address, tuple) and not ipaddress.ip_address(address[0]).is_loopback:
            raise RuntimeError(f"Test wollte an {address} senden")


sys.addaudithook(_only_loopback)


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def close_windows():
    """Räumt die Fenster nach jedem Test weg, sonst wird jeder weitere Test langsamer."""
    yield
    if QApplication.instance():
        for widget in QApplication.topLevelWidgets():
            widget.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def settings(app, tmp_path):
    """Einstellungen in einem temporären Ordner statt in der Windows-Registry."""
    result = AppSettings()
    result._store = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    return result


@pytest.fixture
def x32():
    with SimulatedX32() as desk:
        yield desk
