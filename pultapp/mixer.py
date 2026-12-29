"""Kommunikation mit dem Mischpult Behringer X32 (OSC über UDP).

Nur dieses Modul sendet an das Pult, und nur in ``OscMixer._transmit``. Ein neues
``OscMixer``-Objekt oder eine neue Adresse sendet noch nichts. Ist die IP-Adresse
leer, wird nie etwas gesendet.

Es gibt zwei Arten von Nachrichten:

* Befehle mit einem Wert ändern etwas am Pult (``set_on``, ``set_fader``, ``go_cue``).
* Abfragen ohne Wert ändern nichts (``request``). Das Pult antwortet mit
  derselben Adresse und dem aktuellen Wert.

UDP kennt keine Empfangsbestätigung: Kehrt ein Befehl ohne Fehler zurück, wurde
er abgeschickt. Ob er angekommen ist, zeigt erst die nächste Abfrage.
"""

import socket
from typing import Protocol

from pythonosc.osc_message import OscMessage, ParseError
from pythonosc.osc_message_builder import OscMessageBuilder

# Markierte Zeile der Seite "Scenes" am Pult und welche Liste dort offen ist
SHOW_POSITION = "/-show/prepos/current"
SHOW_CONTROL = "/-prefs/show_control"
SHOW_CONTROL_CUES = 0

# Obergrenze je Aufruf, damit eine Paketflut die Oberfläche nicht blockiert
MAX_PACKETS_PER_READ = 100


class Mixer(Protocol):
    simulated: bool

    def set_address(self, ip: str, port: int) -> None: ...

    def set_on(self, switch: str, on: bool) -> None:
        """Schaltet einen Kanal oder eine Gruppe ein (hörbar) oder aus (stumm)."""

    def set_fader(self, fader: str, level: float) -> None:
        """Stellt einen Fader. 0.0 ist zu, 0.75 ist 0 dB, 1.0 ist +10 dB."""

    def go_cue(self, cue: int) -> None:
        """Ruft einen Cue der geladenen Show auf. Die Zählung beginnt bei 0."""

    def request(self, address: str) -> None:
        """Fragt einen Wert ab. Ändert nichts am Pult."""

    def read_replies(self) -> dict[str, float]:
        """Liefert die seit dem letzten Aufruf eingetroffenen Werte. Wartet nicht."""

    def close(self) -> None:
        """Beendet die Verbindung. Danach wird nichts mehr gesendet."""


class OscMixer:
    simulated = False

    def __init__(self, ip: str, port: int) -> None:
        self._socket: socket.socket | None = None
        self.set_address(ip, port)

    def set_address(self, ip: str, port: int) -> None:
        # Ein neuer Socket verwirft verspätete Antworten der alten Adresse.
        self.close()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.setblocking(False)
        self._target = (ip, port)

    def close(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def set_on(self, switch: str, on: bool) -> None:
        self._send(switch, "ON" if on else "OFF")

    def set_fader(self, fader: str, level: float) -> None:
        self._send(fader, float(level))

    def go_cue(self, cue: int) -> None:
        self._send("/-action/gocue", cue)

    def request(self, address: str) -> None:
        # Eine Abfrage ist nur die Adresse, mit Nullbytes auf ein Vielfaches von 4 gefüllt.
        data = address.encode()
        self._transmit(data + b"\0" * (4 - len(data) % 4))

    def read_replies(self) -> dict[str, float]:
        replies: dict[str, float] = {}
        for _ in range(MAX_PACKETS_PER_READ):
            if self._socket is None:
                break
            try:
                data, sender = self._socket.recvfrom(65535)
            except BlockingIOError:
                break
            except OSError:
                # Windows meldet hier, dass ein früheres Paket nicht zustellbar war.
                continue
            if sender != self._target:
                continue
            try:
                message = OscMessage(data)
            except ParseError:
                continue
            if len(message.params) == 1 and isinstance(message.params[0], (int, float)):
                replies[message.address] = message.params[0]
        return replies

    def _send(self, address: str, value: str | int | float) -> None:
        builder = OscMessageBuilder(address=address)
        builder.add_arg(value)
        self._transmit(builder.build().dgram)

    def _transmit(self, data: bytes) -> None:
        if self._socket is None:
            raise OSError("Verbindung ist geschlossen")
        if not self._target[0]:
            raise OSError("Es ist keine IP-Adresse eingestellt")
        self._socket.sendto(data, self._target)


class SimulatedMixer:
    """Spielt ein Pult nach und merkt sich die Befehle. Öffnet keine Verbindung.

    Zu Beginn sind alle Schalter an, alle Fader auf 0 dB und Cue 0 markiert.
    """

    simulated = True

    def __init__(self) -> None:
        self.sent: list[tuple[str, str | int | float]] = []
        self.values: dict[str, float] = {SHOW_POSITION: 0, SHOW_CONTROL: SHOW_CONTROL_CUES}
        self._replies: dict[str, float] = {}

    def set_address(self, ip: str, port: int) -> None:
        pass

    def set_on(self, switch: str, on: bool) -> None:
        self.sent.append((switch, "ON" if on else "OFF"))
        self.values[switch] = int(on)

    def set_fader(self, fader: str, level: float) -> None:
        self.sent.append((fader, level))
        self.values[fader] = level

    def go_cue(self, cue: int) -> None:
        self.sent.append(("/-action/gocue", cue))
        self.values[SHOW_POSITION] = cue

    def request(self, address: str) -> None:
        default = 0.75 if address.endswith(("/fader", "/level")) else 1
        self._replies[address] = self.values.get(address, default)

    def read_replies(self) -> dict[str, float]:
        replies, self._replies = self._replies, {}
        return replies

    def close(self) -> None:
        pass
