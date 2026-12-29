"""Zustand des Mischpults, wie ihn die App kennt.

Alle Bedienelemente zeigen an, was hier steht, und senden über diese Klasse.
So können zwei Knöpfe für denselben Kanal nichts Widersprüchliches anzeigen.

Der Zustand wird regelmäßig abgefragt. Die App meldet sich bewusst nicht mit
``/xremote`` an, weil das Pult nur wenige solche Anmeldungen zulässt und diese
von Tablets oder X32-Edit gebraucht werden.
"""

from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass
from functools import partial
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Signal

from pultapp.mixer import SHOW_POSITION, Mixer
from pultapp.show import Channel, Group

QUERY_INTERVAL_MS = 1000
READ_INTERVAL_MS = 100
REPLY_TIMEOUT_S = 3.5
SETTLE_TIME_S = 0.3
UNMUTE_TIMEOUT_S = 2.0


@dataclass(frozen=True)
class PendingUnmute:
    """Eine Gruppe, die erst angeht, wenn die anderen Kanäle sicher stumm sind."""

    group: str
    keep: str
    others: tuple[str, ...]
    deadline: float


class Desk(QObject):
    updated = Signal()
    send_failed = Signal(str)
    send_succeeded = Signal()
    mixer_changed = Signal()

    def __init__(self, mixer: Mixer, addresses: Iterable[str]) -> None:
        super().__init__()
        self._mixer = mixer
        self._addresses = tuple(dict.fromkeys(addresses))
        self._watched: tuple[str, ...] = ()
        self._values: dict[str, float] = {}
        self._confirmed: set[str] = set()
        self._last_reply: dict[str, float] = {}
        self._ignore_until: dict[str, float] = {}
        self._pending: PendingUnmute | None = None

        self._query_timer = QTimer(self)
        self._query_timer.timeout.connect(self.request_all)
        self._read_timer = QTimer(self)
        self._read_timer.timeout.connect(self.read_replies)

    def start(self) -> None:
        self.request_all()
        self._query_timer.start(QUERY_INTERVAL_MS)
        self._read_timer.start(READ_INTERVAL_MS)

    def stop(self) -> None:
        self._pending = None
        self._query_timer.stop()
        self._read_timer.stop()

    def set_addresses(self, addresses: Iterable[str]) -> None:
        """Legt neu fest, was immer abgefragt wird."""
        self._pending = None
        self._addresses = tuple(dict.fromkeys(addresses))
        if self._query_timer.isActive():
            self._request(self._addresses)

    def watch(self, addresses: Iterable[str]) -> None:
        """Fragt zusätzlich diese Werte ab, bis eine andere Auswahl kommt.

        So belasten nur die Regler das Pult, die gerade zu sehen sind.
        """
        self._watched = tuple(dict.fromkeys(addresses))
        for address in self._watched:
            if address.endswith("/type"):
                self._values.pop(address, None)
        if self._query_timer.isActive():
            self._request(self._watched)

    def set_address(self, ip: str, port: int) -> None:
        """Wechselt das Pult und vergisst alles über das bisherige."""
        self._mixer.set_address(ip, port)
        self._forget()

    @property
    def simulated(self) -> bool:
        return self._mixer.simulated

    def set_mixer(self, mixer: Mixer) -> None:
        """Wechselt zwischen echtem Pult und Simulation. An das bisherige geht nichts mehr."""
        self._mixer.close()
        self._mixer = mixer
        self._forget()

    def _forget(self) -> None:
        self._values.clear()
        self._confirmed.clear()
        self._last_reply.clear()
        self._ignore_until.clear()
        self._pending = None
        self.mixer_changed.emit()
        self.updated.emit()

    # Zustand lesen

    def value(self, address: str) -> float | None:
        """Letzter bekannter Wert, oder None, solange das Pult nie geantwortet hat."""
        return self._values.get(address)

    def is_on(self, switch: str) -> bool | None:
        value = self.value(switch)
        return None if value is None else value == 1

    def is_reachable(self, address: str) -> bool:
        """Ob das Pult zu dieser Adresse in letzter Zeit geantwortet hat."""
        last = self._last_reply.get(address)
        return last is not None and monotonic() - last <= REPLY_TIMEOUT_S

    def is_confirmed(self, address: str) -> bool:
        """Ob der Wert vom Pult stammt und nicht nur gesendet wurde."""
        return address in self._confirmed and self.is_reachable(address)

    @property
    def all_reachable(self) -> bool:
        return self.are_reachable(self._addresses)

    def are_reachable(self, addresses: Iterable[str]) -> bool:
        return all(
            address in self._values if address.endswith("/type") else self.is_reachable(address)
            for address in addresses
        )

    # Abfragen

    def request_all(self) -> None:
        self._request((*self._addresses, *self._watched))

    def _request(self, addresses: Iterable[str]) -> None:
        for address in addresses:
            # Der Abgriff ändert sich im Betrieb nicht. Eine Antwort je Öffnen genügt.
            if address.endswith("/type") and address in self._values:
                continue
            # Ist das Netzwerk weg, bleibt die Antwort aus und die Anzeige zeigt das.
            with suppress(OSError):
                self._mixer.request(address)

    def read_replies(self) -> None:
        now = monotonic()
        for address, value in self._mixer.read_replies().items():
            known = address in self._addresses or address in self._watched
            if not known or not self._is_valid(address, value):
                continue
            self._last_reply[address] = now
            # Kurz nach einem Befehl zeigen Antworten noch den alten Zustand.
            if now >= self._ignore_until.get(address, 0):
                self._values[address] = value
                self._confirmed.add(address)
        self._continue_unmute(now)
        self.updated.emit()

    @staticmethod
    def _is_valid(address: str, value: float) -> bool:
        if address.endswith("/on"):
            return value in (0, 1)
        if address.endswith(("/fader", "/level")):
            return 0 <= value <= 1
        return True

    # Befehle

    def set_on(self, switch: str, on: bool) -> None:
        pending = self._pending
        if pending and switch in (pending.group, pending.keep, *pending.others):
            self._pending = None
        self._command(switch, int(on), lambda: self._mixer.set_on(switch, on))

    def unmute_group_for(self, group: Group, channel: Channel) -> None:
        """Schaltet Kanal und Gruppe an, sodass nur dieser eine Kanal zu hören ist.

        Zuerst werden alle anderen Kanäle stumm geschaltet. Befehle können unterwegs
        verloren gehen. Die Gruppe geht deshalb erst an, wenn das Pult jeden Mute
        bestätigt hat, sonst bleibt sie stumm und es erscheint eine Meldung.
        """
        self._pending = None
        others = tuple(c.switch for c in group.channels if c != channel)
        for switch in others:
            if not self._command(switch, 0, partial(self._mixer.set_on, switch, False)):
                return
        self._pending = PendingUnmute(
            group.switch, channel.switch, others, monotonic() + UNMUTE_TIMEOUT_S
        )

    def _continue_unmute(self, now: float) -> None:
        pending = self._pending
        if pending is None:
            return
        if now > pending.deadline:
            self._pending = None
            self.send_failed.emit(
                "Die Gruppe bleibt stumm, weil das Pult die anderen Kanäle nicht als stumm meldet"
            )
        elif all(s in self._confirmed and self._values[s] == 0 for s in pending.others):
            self._pending = None
            # Der Kanal zuerst: Solange die Gruppe stumm ist, hört man ihn noch nicht.
            if self.is_on(pending.keep) is not True and not self._command(
                pending.keep, 1, lambda: self._mixer.set_on(pending.keep, True)
            ):
                return
            self.set_on(pending.group, True)
        else:
            # Nicht auf die nächste Abfragerunde warten.
            for switch in pending.others:
                with suppress(OSError):
                    self._mixer.request(switch)

    def set_fader(self, fader: str, level: float) -> None:
        self._command(fader, level, lambda: self._mixer.set_fader(fader, level))

    def go_cue(self, cue: int) -> None:
        self._pending = None
        self._command(SHOW_POSITION, cue, lambda: self._mixer.go_cue(cue))

    def _command(self, address: str, value: float, send: Callable[[], None]) -> bool:
        """Liefert, ob der Befehl abgeschickt wurde."""
        try:
            send()
        except OSError as error:
            self.send_failed.emit(str(error))
            self.updated.emit()
            return False
        self._values[address] = value
        self._confirmed.discard(address)
        self._ignore_until[address] = monotonic() + SETTLE_TIME_S
        self.send_succeeded.emit()
        self.updated.emit()
        return True
