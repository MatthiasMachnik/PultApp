"""Was am Mischpult liegt: Kanäle, Gruppen und Cues.

Stand der Pult-Sicherung vom 26.07.2026. Ändert sich die Belegung am Pult,
muss sie hier angepasst werden.
"""

from dataclasses import dataclass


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


PULPIT = Channel("Pult", 1)
PREACHER = Group("Prediger", 1, (PULPIT, Channel("Prediger", 2), Channel("Übersetzer", 3)))
VOCALS = Group("Vocals", 2, (Channel("Gesangleiter", 4), Channel("Grün", 5), Channel("Rot", 6)))
STREAM = Group("Stream", 8)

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
