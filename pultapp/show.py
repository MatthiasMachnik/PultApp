"""Was am Mischpult liegt: Kanäle, Gruppen, Monitore und Cues.

Stand der Pult-Sicherung vom 26.07.2026. Die Mikros und die Busse der Monitore sind
nur die Vorgabe. Man kann sie in der App unter Einstellungen > Konfiguration ändern.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Channel:
    name: str
    number: int

    @property
    def switch(self) -> str:
        return f"/ch/{self.number:02}/mix/on"


@dataclass(frozen=True)
class Group:
    name: str
    dca: int
    channels: tuple[Channel, ...] = ()

    @property
    def switch(self) -> str:
        return f"/dca/{self.dca}/on"

    @property
    def fader(self) -> str:
        return f"/dca/{self.dca}/fader"


@dataclass(frozen=True)
class Send:
    """Weg eines Kanals in einen Bus. Sein Pegel gilt nur für diesen Bus."""

    channel: int
    bus: int

    @property
    def fader(self) -> str:
        return f"/ch/{self.channel:02}/mix/{self.bus:02}/level"

    @property
    def switch(self) -> str:
        return f"/ch/{self.channel:02}/mix/{self.bus:02}/on"

    @property
    def tap(self) -> str:
        """Wo der Kanal abgegriffen wird. Das Pult speichert es je Buspaar beim ungeraden Bus."""
        return f"/ch/{self.channel:02}/mix/{(self.bus - 1) | 1:02}/type"


@dataclass(frozen=True)
class Monitor:
    """Ein Bühnenmonitor. ``name`` ist der Titel seines Tabs."""

    name: str
    bus: int

    @property
    def switch(self) -> str:
        return f"/bus/{self.bus:02}/mix/on"

    @property
    def fader(self) -> str:
        return f"/bus/{self.bus:02}/mix/fader"

    @property
    def dca(self) -> int | None:
        return BUS_DCAS.get(self.bus)

    @property
    def dca_switch(self) -> str | None:
        return f"/dca/{self.dca}/on" if self.dca else None

    def addresses(self, channels: Iterable[int]) -> tuple[str, ...]:
        """Alles, was für diesen Monitor abgefragt wird. 0 steht für einen leeren Platz."""
        sends = [Send(channel, self.bus) for channel in channels if channel]
        return (
            self.switch,
            self.fader,
            *([self.dca_switch] if self.dca_switch else []),
            *(address for send in sends for address in (send.fader, send.switch, send.tap)),
        )


PULPIT = Channel("Pult", 1)
PREACHER = Group("Prediger", 1, (PULPIT, Channel("Prediger", 2), Channel("Übersetzer", 3)))
VOCALS = Group("Vocals", 2, (Channel("Gesangleiter", 4), Channel("Grün", 5), Channel("Rot", 6)))
STREAM = Group("Stream", 8)

MIC_SLOTS = 6

BUS_COUNT = 16
MONITORS = (Monitor("Monitor Pult", 12), Monitor("Monitor Keyb", 11), Monitor("Monitor Key2", 13))
MONITOR_SLOTS = 16

# Kanäle eines Monitors, solange man nichts anderes wählt. Bei anderen Bussen ist er leer.
MONITOR_CHANNELS = {
    11: (1, 2, 3, 4),
    12: (1, 2, 3, 4, 5, 6, 15, 16),
    13: (1, 2, 3, 4, 15, 16),
}

# Busse, die am Pult in einer DCA-Gruppe sind
BUS_DCAS = {9: 5, 10: 5, 12: 7, 15: 6, 16: 6}

# Bei diesem Abgriff ist der Kanal dem Bus fest zugeordnet (Subgruppe), ohne eigenen Pegel.
TAP_SUBGROUP = 5

CHANNEL_COUNT = 32
CHANNEL_NAMES = {
    1: "Pult",
    2: "Prediger",
    3: "Übersetzer",
    4: "Gesangleiter",
    5: "Grün",
    6: "Rot",
    7: "Raum L",
    8: "Raum R",
    9: "Piano L",
    10: "Piano R",
    11: "Bass",
    12: "Mandoline",
    13: "Klarinette",
    14: "AcousticGtr",
    15: "Keys L",
    16: "Keys R",
    17: "PC L",
    18: "PC R",
    19: "CD L",
    20: "CD R",
    24: "Transl.AUX1",
    25: "Gast",
    32: "RTA Mic",
}


def channel_name(number: int) -> str:
    return CHANNEL_NAMES.get(number, f"Kanal {number}")


def compact(channels: Iterable[int]) -> list[int]:
    """Rückt gewählte Kanäle ohne Lücken nach vorn. 0 ist ein leerer Platz."""
    return sorted(channels, key=lambda channel: channel == 0)


def bus_name(number: int) -> str:
    return next((m.name for m in MONITORS if m.bus == number), f"Bus {number}")


@dataclass(frozen=True)
class Layout:
    """Was auf den Tabs "Mikros" und der Monitore liegt."""

    preacher: Group = PREACHER
    vocals: Group = VOCALS
    monitors: tuple[Monitor, ...] = MONITORS

    @property
    def pulpit_group(self) -> Group:
        """Alles, was „Pult-Mikro“ stumm schaltet, bevor es die Gruppe öffnet.

        Die üblichen Kanäle gehören am Pult auch dann zur Gruppe, wenn man sie im Tab
        ausblendet. Sonst wären sie danach unbemerkt offen.
        """
        channels = dict.fromkeys((*PREACHER.channels, *self.preacher.channels))
        return replace(PREACHER, channels=tuple(channels))


# Name und Position in der Show. Die Zählung beginnt bei 0.
CUES = {
    0: "Stille Zeit",
    1: "Musiker",
    2: "Einleitung",
    3: "Gebet",
    4: "Special",
    5: "Predigt",
    6: "Ausleitung",
    7: "Musiker",
    8: "Stille Zeit",
}
