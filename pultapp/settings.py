"""Gespeicherte Einstellungen.

Speicherort und Schlüssel sind dieselben wie in Version 1, damit IP-Adresse,
Fenstergröße und Design erhalten bleiben.
"""

from ipaddress import AddressValueError, IPv4Address

from PySide6.QtCore import QPoint, QSettings, QSize

DEFAULT_PORT = 10023


def is_valid_ip(text: str) -> bool:
    try:
        return not IPv4Address(text).is_unspecified
    except AddressValueError:
        return False


class AppSettings:
    def __init__(self) -> None:
        self._store = QSettings("PultApp", "Settings")

    @property
    def mixer_ip(self) -> str:
        """IP-Adresse des Pults, oder leer, solange auf diesem Gerät keine eingetragen ist."""
        value = str(self._store.value("mixerIP", ""))
        return value if is_valid_ip(value) else ""

    @mixer_ip.setter
    def mixer_ip(self, ip: str) -> None:
        self._store.setValue("mixerIP", ip)

    @property
    def mixer_port(self) -> int:
        try:
            port = int(str(self._store.value("mixerPort", DEFAULT_PORT)))
        except ValueError:
            return DEFAULT_PORT
        return port if 0 < port < 65536 else DEFAULT_PORT

    @property
    def simulation(self) -> bool:
        """Ob zuletzt in der App die Simulation gewählt wurde."""
        return str(self._store.value("mode")) == "Simulation"

    @simulation.setter
    def simulation(self, on: bool) -> None:
        self._store.setValue("mode", "Simulation" if on else "Mixer")

    @property
    def dark_theme(self) -> bool:
        return self._store.value("theme selection", "Dark") == "Dark"

    @property
    def window_size(self) -> QSize:
        value = self._store.value("window size")
        return value if isinstance(value, QSize) else QSize(500, 500)

    @window_size.setter
    def window_size(self, size: QSize) -> None:
        self._store.setValue("window size", size)

    @property
    def window_position(self) -> QPoint:
        value = self._store.value("window position")
        return value if isinstance(value, QPoint) else QPoint(0, 0)

    @window_position.setter
    def window_position(self, position: QPoint) -> None:
        self._store.setValue("window position", position)
