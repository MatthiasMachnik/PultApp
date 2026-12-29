"""Auswahllisten für Kanäle und Busse."""

from collections.abc import Iterable, Sequence

from PySide6.QtGui import QStandardItemModel, QWheelEvent
from PySide6.QtWidgets import QComboBox, QSizePolicy

from pultapp.show import BUS_COUNT, CHANNEL_COUNT, bus_name, channel_name


class NumberChooser(QComboBox):
    """Auswahl einer Nummer. Reagiert nicht auf das Mausrad."""

    def __init__(self, entries: Iterable[tuple[str, int]]) -> None:
        super().__init__()
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setMaxVisibleItems(20)
        self.setStyleSheet("font-size: 12px;")
        for text, number in entries:
            self.addItem(text, number)
        self.view().setMinimumWidth(150)

    @classmethod
    def for_channels(cls) -> "NumberChooser":
        """Alle Kanäle und ein leerer Eintrag mit der Nummer 0."""
        return cls([("–", 0), *((channel_name(n), n) for n in range(1, CHANNEL_COUNT + 1))])

    @classmethod
    def for_buses(cls) -> "NumberChooser":
        entries = []
        for number in range(1, BUS_COUNT + 1):
            name = bus_name(number)
            entries.append((name if name == f"Bus {number}" else f"Bus {number}: {name}", number))
        return cls(entries)

    @property
    def number(self) -> int:
        return int(self.currentData())

    @number.setter
    def number(self, number: int) -> None:
        self.setCurrentIndex(self.findData(number))

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()

    def set_taken(self, taken: set[int]) -> None:
        model = self.model()
        assert isinstance(model, QStandardItemModel)
        for index in range(self.count()):
            model.item(index).setEnabled(self.itemData(index) not in taken)


def block_taken(choosers: Sequence[NumberChooser]) -> None:
    """Sperrt in jeder Liste, was eine andere schon gewählt hat. 0 bleibt immer frei."""
    taken = {chooser.number for chooser in choosers} - {0}
    for chooser in choosers:
        chooser.set_taken(taken - {chooser.number})
