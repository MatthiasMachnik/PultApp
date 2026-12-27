"""Simuliertes X32 auf diesem Rechner (127.0.0.1).

Namen, Gruppen und Cues stammen aus der Sicherung im Ordner
"Behringer X32 Einstellungen".
"""

import socket
import struct

from pythonosc.osc_message import OscMessage

CHANNEL_NAMES = {
    1: "Pult",
    2: "Prediger",
    3: "Uebersetzer",
    4: "Gesangleiter",
    5: "Gruen",
    6: "Rot",
}
DCA_NAMES = {1: "Prediger", 2: "Vocals", 8: "Stream"}
DCA_CHANNELS = {1: [1, 2, 3], 2: [4, 5, 6]}
CUE_NAMES = [
    "Stille Zeit",
    "Musiker",
    "Einleitung",
    "Gebet",
    "Special",
    "Predigt",
    "Ausleitung",
    "Musiker",
    "Stille Zeit",
    "Stream Bieselsbe",
    "B. Frank Transla",
]


class SimulatedX32:
    def __init__(self):
        self.values = {f"/ch/{number:02}/mix/on": 1 for number in CHANNEL_NAMES}
        self.values |= {f"/dca/{number}/on": 1 for number in DCA_NAMES}
        self.values |= {
            "/dca/1/fader": 0.75,
            "/dca/2/fader": 0.5,
            "/-show/prepos/current": 0,
            "/-prefs/show_control": 0,
        }

    def __enter__(self):
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.bind(("127.0.0.1", 0))
        self.ip, self.port = self._socket.getsockname()
        return self

    def __exit__(self, *_):
        self._socket.close()

    def receive_raw(self):
        self._socket.settimeout(2)
        data, self.client = self._socket.recvfrom(1024)
        return data

    def receive(self):
        message = OscMessage(self.receive_raw())
        return message.address, *message.params

    def answer_queries(self):
        """Beantwortet eine Abfragerunde wie das Pult und liefert die Adressen."""
        addresses = []
        for _ in self.values:
            query = self.receive_raw()
            assert b"," not in query, "Abfrage darf keinen Wert enthalten"
            address = query.rstrip(b"\0").decode()
            value = self.values[address]
            tag, layout = (b",f\0\0", ">f") if isinstance(value, float) else (b",i\0\0", ">i")
            self.reply(query + tag + struct.pack(layout, value))
            addresses.append(address)
        return addresses

    def reply(self, data):
        self._socket.sendto(data, self.client)

    def is_silent(self):
        self._socket.settimeout(0.2)
        try:
            self._socket.recv(1024)
        except TimeoutError:
            return True
        return False
