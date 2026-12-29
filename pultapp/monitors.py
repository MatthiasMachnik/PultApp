"""Tabs für die Bühnenmonitore."""

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pultapp.choosers import NumberChooser, block_taken
from pultapp.controls import GRAY, GREEN, NOT_CONFIRMED, ORANGE, RED, DeskFader, MuteButton
from pultapp.desk import Desk
from pultapp.settings import AppSettings
from pultapp.show import TAP_SUBGROUP, Monitor, Send, compact

STRIP_WIDTH = 100


class SendButton(MuteButton):
    """Schaltet einen Kanal nur in diesem Monitor an oder aus."""

    font_size = 16

    def __init__(self, desk: Desk, send: Send) -> None:
        super().__init__(desk, "", send.switch)
        self.setFixedHeight(40)

    def text_for(self, color: str) -> str:
        return {GREEN: "an", RED: "aus"}.get(color, "")


class BusMuteButton(MuteButton):
    """Schaltet den ganzen Monitor. Orange heißt: Seine DCA-Gruppe ist stumm."""

    font_size = 16

    def __init__(self, desk: Desk, monitor: Monitor) -> None:
        super().__init__(desk, "Mute", monitor.switch, monitor.dca_switch)
        self.setFixedHeight(40)

    def text_for(self, color: str) -> str:
        return {GREEN: "an", RED: "stumm", ORANGE: "DCA stumm", GRAY: "Mute"}[color]


class SendStrip(QWidget):
    """Ein Platz: Kanalauswahl, Fader und Schalter für den Weg in den Monitor."""

    channel_changed = Signal()

    def __init__(self, desk: Desk, bus: int, channel: int) -> None:
        super().__init__()
        self._desk = desk
        self._bus = bus
        self.send: Send | None = None
        self.button: SendButton | None = None
        self.setFixedWidth(STRIP_WIDTH)

        self.chooser = NumberChooser.for_channels()
        self.fader = DeskFader(desk, None)
        self._button_box = QVBoxLayout()
        self._button_box.setContentsMargins(0, 0, 0, 0)
        button_area = QWidget()
        button_area.setFixedHeight(40)
        button_area.setLayout(self._button_box)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.chooser)
        layout.addWidget(self.fader, 1, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(button_area)

        with QSignalBlocker(self.chooser):
            self.chooser.number = channel
        self._show_channel()
        self.chooser.currentIndexChanged.connect(self._choose)
        desk.updated.connect(self.refresh)

    @property
    def channel(self) -> int:
        return self.chooser.number

    @property
    def is_subgroup(self) -> bool:
        return self.send is not None and self._desk.value(self.send.tap) == TAP_SUBGROUP

    def set_channel(self, channel: int) -> None:
        if channel != self.channel:
            with QSignalBlocker(self.chooser):
                self.chooser.number = channel
            self._show_channel()

    def _choose(self) -> None:
        self._show_channel()
        self.channel_changed.emit()

    def _show_channel(self) -> None:
        """Zeigt den gewählten Kanal. An das Pult geht dabei kein Befehl."""
        self.send = Send(self.channel, self._bus) if self.channel else None
        self.chooser.setItemText(0, "– entfernen –" if self.channel else "+ Kanal")
        if self.button is not None:
            self._desk.updated.disconnect(self.button.refresh)
            self._button_box.removeWidget(self.button)
            self.button.hide()
            self.button.deleteLater()
            self.button = None
        if self.send is not None:
            self.button = SendButton(self._desk, self.send)
            self._button_box.addWidget(self.button)
        self.fader.set_address(self.send.fader if self.send else None)
        self.refresh()

    def refresh(self) -> None:
        self.fader.set_fixed(self.is_subgroup)


class MonitorPanel(QWidget):
    """Tab eines Monitors: links fest die Summe, daneben bis zu 16 Kanäle zum Schieben."""

    selection_changed = Signal()

    def __init__(self, desk: Desk, settings: AppSettings, monitor: Monitor) -> None:
        super().__init__()
        self._desk = desk
        self._settings = settings
        self.monitor = monitor

        channels = settings.monitor_channels(monitor)
        self.strips = [SendStrip(desk, monitor.bus, channel) for channel in channels]
        content = QWidget()
        strips = QHBoxLayout(content)
        strips.setContentsMargins(0, 0, 0, 0)
        strips.setSpacing(4)
        for strip in self.strips:
            strips.addWidget(strip)
            strip.channel_changed.connect(self._selection_changed)
        strips.addStretch()
        scroll = QScrollArea()
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        content.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(content.minimumSizeHint().height() + 20)

        title = QLabel("Summe")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFixedHeight(34)
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        self.fader = DeskFader(desk, monitor.fader)
        self.mute_button = BusMuteButton(desk, monitor)
        # Abgesetzt, damit man die Summe nicht mit einem Kanal verwechselt.
        master = QFrame()
        master.setObjectName("master")
        master.setStyleSheet("#master { background: #5a5a5a; border-radius: 6px; }")
        master.setFixedWidth(STRIP_WIDTH + 12)
        master_layout = QVBoxLayout(master)
        # Unten gleich viel Platz wie für den Rollbalken der Kanäle
        master_layout.setContentsMargins(6, 0, 6, scroll.horizontalScrollBar().sizeHint().height())
        master_layout.addWidget(title)
        master_layout.addWidget(self.fader, 1, Qt.AlignmentFlag.AlignHCenter)
        master_layout.addWidget(self.mute_button)

        row = QHBoxLayout()
        row.setSpacing(20)
        row.addWidget(master)
        row.addWidget(scroll, 1)
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addLayout(row, 1)
        layout.addWidget(self.status)

        self._arrange()
        desk.updated.connect(self.refresh)
        self.refresh()

    @property
    def channels(self) -> list[int]:
        return [strip.channel for strip in self.strips]

    def addresses(self) -> tuple[str, ...]:
        return self.monitor.addresses(self.channels)

    def _arrange(self) -> None:
        """Zeigt die gewählten Kanäle ohne Lücken und dahinter einen leeren Platz."""
        channels = compact(self.channels)
        for index, (strip, channel) in enumerate(zip(self.strips, channels, strict=True)):
            strip.set_channel(channel)
            strip.setVisible(index == 0 or channels[index - 1] != 0)
        block_taken([strip.chooser for strip in self.strips])

    def _selection_changed(self) -> None:
        self._arrange()
        self._settings.set_monitor_channels(self.monitor, self.channels)
        self.selection_changed.emit()
        self.refresh()

    def refresh(self) -> None:
        dca = self.monitor.dca_switch
        if not self._desk.are_reachable(self.addresses()):
            self.status.setText(NOT_CONFIRMED)
        elif any(strip.is_subgroup for strip in self.strips):
            self.status.setText("fest: am Pult als Subgruppe eingestellt, ohne eigenen Pegel")
        elif dca and self._desk.is_on(dca) is False:
            self.status.setText(f"DCA {self.monitor.dca} am Pult ist stumm, der Monitor also auch")
        else:
            self.status.clear()
