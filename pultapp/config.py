"""Seite "Konfiguration": IP-Adresse, Mikros und Busse der Monitore."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from pultapp.choosers import NumberChooser, block_taken
from pultapp.settings import AppSettings, is_valid_ip
from pultapp.show import (
    MIC_SLOTS,
    MONITORS,
    PREACHER,
    VOCALS,
    Channel,
    Group,
    Layout,
    Monitor,
    bus_name,
    channel_name,
)

NAME_LENGTH = 20


class MonitorRow:
    """Bus und Name eines Monitor-Tabs."""

    def __init__(self) -> None:
        self.bus = NumberChooser.for_buses()
        self.name = QLineEdit()
        self.name.setMaxLength(NAME_LENGTH)
        self.name.setFixedHeight(34)
        self._previous = self.bus.number
        self.bus.currentIndexChanged.connect(self._bus_changed)

    def _bus_changed(self) -> None:
        # Einen selbst eingetragenen Namen nicht überschreiben
        if self.name.text().strip() in ("", bus_name(self._previous)):
            self.name.setText(bus_name(self.bus.number))
        self._previous = self.bus.number

    def show_monitor(self, monitor: Monitor) -> None:
        self.bus.number = monitor.bus
        self.name.setText(monitor.name)

    @property
    def monitor(self) -> Monitor:
        return Monitor(self.name.text().strip() or bus_name(self.bus.number), self.bus.number)


class ConfigDialog(QDialog):
    """Zeigt die gespeicherte Konfiguration. Speichern muss sie das Hauptfenster."""

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("Konfiguration")
        self.setMinimumWidth(480)

        mixer_box = QGroupBox("Mischpult")
        self.ip_edit = QLineEdit(settings.mixer_ip)
        self.ip_edit.setPlaceholderText("noch nicht eingetragen")
        QFormLayout(mixer_box).addRow("IP-Adresse:", self.ip_edit)

        mic_box = QGroupBox("Tab „Mikros“")
        mic_grid = QGridLayout(mic_box)
        self.mics = {
            group.dca: [NumberChooser.for_channels() for _ in range(MIC_SLOTS)]
            for group in (PREACHER, VOCALS)
        }
        for column, group in enumerate((PREACHER, VOCALS)):
            mic_grid.addWidget(QLabel(f"{group.name} (DCA {group.dca})"), 0, column)
            mic_grid.setColumnStretch(column, 1)
            for row, chooser in enumerate(self.mics[group.dca], 1):
                mic_grid.addWidget(chooser, row, column)
        self._mic_choosers = [c for choosers in self.mics.values() for c in choosers]
        for chooser in self._mic_choosers:
            chooser.currentIndexChanged.connect(lambda: block_taken(self._mic_choosers))

        monitor_box = QGroupBox("Monitor-Tabs")
        monitor_grid = QGridLayout(monitor_box)
        monitor_grid.addWidget(QLabel("Bus"), 0, 0)
        monitor_grid.addWidget(QLabel("Name im Tab"), 0, 1)
        self.monitors = [MonitorRow() for _ in MONITORS]
        buses = [row.bus for row in self.monitors]
        for index, monitor_row in enumerate(self.monitors, 1):
            monitor_grid.addWidget(monitor_row.bus, index, 0)
            monitor_grid.addWidget(monitor_row.name, index, 1)
            monitor_row.bus.currentIndexChanged.connect(lambda: block_taken(buses))
        monitor_grid.setColumnStretch(0, 1)
        monitor_grid.setColumnStretch(1, 1)

        note = QLabel("Wird nur auf diesem Gerät gespeichert und ändert nichts am Pult.")
        note.setWordWrap(True)
        buttons = QDialogButtonBox()
        role = QDialogButtonBox.ButtonRole
        buttons.addButton("Speichern", role.AcceptRole).clicked.connect(self.accept)
        buttons.addButton("Abbrechen", role.RejectRole).clicked.connect(self.reject)
        self.default_button = buttons.addButton("Mikros und Monitore zurücksetzen", role.ResetRole)
        self.default_button.clicked.connect(lambda: self.show_layout(Layout()))

        box = QVBoxLayout(self)
        for widget in (mixer_box, mic_box, monitor_box, note, buttons):
            box.addWidget(widget)
        self.show_layout(settings.layout)

    def show_layout(self, layout: Layout) -> None:
        for group in (layout.preacher, layout.vocals):
            numbers = [channel.number for channel in group.channels]
            numbers += [0] * (MIC_SLOTS - len(numbers))
            for chooser, number in zip(self.mics[group.dca], numbers, strict=True):
                chooser.number = number
        for row, monitor in zip(self.monitors, layout.monitors, strict=True):
            row.show_monitor(monitor)
        block_taken(self._mic_choosers)
        block_taken([row.bus for row in self.monitors])

    @property
    def ip(self) -> str:
        return self.ip_edit.text().strip()

    @property
    def layout_choice(self) -> Layout:
        return Layout(
            self._group(PREACHER),
            self._group(VOCALS),
            tuple(row.monitor for row in self.monitors),
        )

    def _group(self, group: Group) -> Group:
        numbers = [chooser.number for chooser in self.mics[group.dca] if chooser.number]
        channels = tuple(Channel(channel_name(number), number) for number in numbers)
        return Group(group.name, group.dca, channels)

    def accept(self) -> None:
        # Ohne Adresse kann man weiter in der Simulation arbeiten.
        if self.ip != self._settings.mixer_ip and not is_valid_ip(self.ip):
            QMessageBox.warning(self, "Konfiguration", f"„{self.ip}“ ist keine gültige IP-Adresse.")
            return
        super().accept()
