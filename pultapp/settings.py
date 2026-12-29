"""Gespeicherte Einstellungen.

Speicherort und Schlüssel sind dieselben wie in Version 1, damit IP-Adresse,
Fenstergröße und Design erhalten bleiben.
"""

from ipaddress import AddressValueError, IPv4Address

from PySide6.QtCore import QPoint, QSettings, QSize

from pultapp.show import (
    BUS_COUNT,
    CHANNEL_COUNT,
    MIC_SLOTS,
    MONITOR_CHANNELS,
    MONITOR_SLOTS,
    MONITORS,
    PREACHER,
    VOCALS,
    Channel,
    Group,
    Layout,
    Monitor,
    channel_name,
    compact,
)

DEFAULT_PORT = 10023


def is_valid_ip(text: str) -> bool:
    try:
        return not IPv4Address(text).is_unspecified
    except AddressValueError:
        return False


def parse_slots(text: str, slots: int) -> list[int] | None:
    """Liest Kanäle wie "1-2-0". 0 ist ein leerer Platz. None heißt ungültig."""
    try:
        channels = [int(part) for part in text.split("-")]
    except ValueError:
        return None
    chosen = [channel for channel in channels if channel]
    if len(channels) != slots or len(set(chosen)) != len(chosen):
        return None
    return channels if all(0 <= channel <= CHANNEL_COUNT for channel in channels) else None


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

    def monitor_channels(self, monitor: Monitor) -> list[int]:
        """Kanäle eines Monitors ohne Lücken, aufgefüllt mit 0 auf 16 Plätze."""
        text = str(self._store.value(f"monitor bus {monitor.bus}", ""))
        default = MONITOR_CHANNELS.get(monitor.bus, ())
        channels = parse_slots(text, MONITOR_SLOTS)
        return compact(channels or [*default, *[0] * (MONITOR_SLOTS - len(default))])

    def set_monitor_channels(self, monitor: Monitor, channels: list[int]) -> None:
        self._store.setValue(f"monitor bus {monitor.bus}", "-".join(map(str, channels)))

    @property
    def layout(self) -> Layout:
        """Belegung der Tabs. Fehlt etwas oder ist es ungültig, gilt die Vorgabe."""
        groups = [self._group(PREACHER), self._group(VOCALS)]
        numbers = [channel.number for group in groups for channel in group.channels]
        if len(set(numbers)) != len(numbers):
            groups = [PREACHER, VOCALS]
        return Layout(groups[0], groups[1], self._monitors())

    @layout.setter
    def layout(self, layout: Layout) -> None:
        for group in (layout.preacher, layout.vocals):
            numbers = [channel.number for channel in group.channels]
            numbers += [0] * (MIC_SLOTS - len(numbers))
            self._store.setValue(f"mics dca {group.dca}", "-".join(map(str, numbers)))
        self._store.setValue("monitor order", 2)
        for index, monitor in enumerate(layout.monitors, 1):
            self._store.setValue(f"monitor tab {index} bus", monitor.bus)
            self._store.setValue(f"monitor tab {index} name", monitor.name)

    def _group(self, default: Group) -> Group:
        numbers = parse_slots(str(self._store.value(f"mics dca {default.dca}", "")), MIC_SLOTS)
        if numbers is None:
            return default
        channels = tuple(Channel(channel_name(number), number) for number in numbers if number)
        return Group(default.name, default.dca, channels)

    def _monitors(self) -> tuple[Monitor, ...]:
        result = []
        for index, default in enumerate(MONITORS, 1):
            try:
                bus = int(str(self._store.value(f"monitor tab {index} bus", default.bus)))
            except ValueError:
                return MONITORS
            name = str(self._store.value(f"monitor tab {index} name", default.name)).strip()
            result.append(Monitor(name or f"Bus {bus}", bus))
        buses = {monitor.bus for monitor in result}
        valid = len(buses) == len(MONITORS) and all(1 <= bus <= BUS_COUNT for bus in buses)
        if not valid:
            return MONITORS
        # Bis 2.10 stand "Monitor Pult" (Bus 12) an zweiter Stelle, seitdem vorn.
        if not self._store.contains("monitor order") and result[1].bus == 12:
            result[:2] = reversed(result[:2])
        return tuple(result)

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
