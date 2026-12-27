"""Bedienelemente für das Mischpult."""

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from pultapp.desk import Desk
from pultapp.mixer import SHOW_CONTROL, SHOW_CONTROL_CUES, SHOW_POSITION
from pultapp.show import CUES, PREACHER, PULPIT, STREAM, VOCALS, Group

GREEN = "green"
RED = "red"
FRAME = "#2ecc40"
ORANGE = "#b35900"
GRAY = "gray"

FADER_STEPS = 1023
FADER_SEND_INTERVAL_MS = 50

NOT_CONFIRMED = "Zustand vom Pult nicht bestätigt"


class MuteButton(QPushButton):
    """Schaltet einen Kanal oder eine Gruppe.

    Grün heißt an, rot heißt stumm, grau heißt noch unbekannt. Orange heißt:
    Der Kanal ist an, aber seine Gruppe ist stumm, man hört ihn also nicht.
    Ein Fragezeichen heißt: Das Pult hat diesen Zustand nicht bestätigt.
    """

    font_size = 20

    def __init__(self, desk: Desk, label: str, switch: str, group: str | None = None) -> None:
        super().__init__()
        self._desk = desk
        self._label = label
        self._switch = switch
        self._group = group
        self._shown_on: bool | None = None
        self._group_muted = False
        self.color = ""
        self.setFixedHeight(50)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.clicked.connect(self._toggle)
        desk.updated.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        # Während des Drückens nicht umschalten: Es gilt, was beim Drücken zu sehen war.
        if self.isDown():
            return
        self._shown_on = self._desk.is_on(self._switch)
        self._group_muted = self._group is not None and self._desk.is_on(self._group) is False
        if self._shown_on is None:
            color = GRAY
        elif not self._shown_on:
            color = RED
        else:
            color = ORANGE if self._group_muted else GREEN

        text = self.text_for(color)
        self.setText(text if self._desk.is_confirmed(self._switch) else f"{text} ?")
        if color != self.color:
            self.color = color
            self.setStyleSheet(
                f"QPushButton {{ background: {color}; font-size: {self.font_size}px; }}"
            )

    def text_for(self, color: str) -> str:
        return self._label

    def _toggle(self) -> None:
        # Bei unbekanntem Zustand schaltet der erste Klick stumm.
        self._desk.set_on(self._switch, self._shown_on is False)


class PulpitMicButton(MuteButton):
    """Schaltet das Pult-Mikro und ist in jedem Tab sichtbar.

    Ist seine Gruppe stumm, führt ein Klick immer zu Grün: Die anderen Kanäle werden
    stumm geschaltet, danach gehen Kanal und Gruppe an.
    """

    font_size = 25

    def __init__(self, desk: Desk) -> None:
        super().__init__(desk, "Pult-Mikro", PULPIT.switch, PREACHER.switch)

    def text_for(self, color: str) -> str:
        endings = {GREEN: " AN", RED: " STUMM", ORANGE: " an, Gruppe stumm", GRAY: ""}
        return self._label + endings[color]

    def _toggle(self) -> None:
        if self._shown_on is not None and self._group_muted:
            self._desk.unmute_group_for(PREACHER, PULPIT)
        else:
            super()._toggle()


def level_to_text(level: float) -> str:
    """Rechnet die Faderstellung mit der Kennlinie des X32 in dB um."""
    if level <= 0:
        return "-∞ dB"
    if level >= 0.5:
        db = 40 * level - 30
    elif level >= 0.25:
        db = 80 * level - 50
    elif level >= 0.0625:
        db = 160 * level - 70
    else:
        db = 480 * level - 90
    # + 0.0 macht aus -0.0 eine normale Null
    return f"{round(db, 1) + 0.0:.1f} dB"


class FaderSlider(QSlider):
    """Schieberegler, der nicht versehentlich mit dem Mausrad verstellt wird."""

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


class GroupFader(QWidget):
    """DCA-Fader einer Gruppe.

    Er ist gesperrt, solange die Stellung am Pult nicht bekannt ist. Sonst
    könnte die erste Bewegung die Lautstärke springen lassen.
    """

    def __init__(self, desk: Desk, fader: str) -> None:
        super().__init__()
        self._desk = desk
        self._fader = fader
        self.slider = FaderSlider(Qt.Orientation.Vertical)
        self.slider.setRange(0, FADER_STEPS)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(25)  # etwa 1 dB im oberen Bereich
        self.slider.valueChanged.connect(self._moved)
        self.label = QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setFixedWidth(65)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.slider, 1, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.label)

        # Beim Ziehen höchstens alle 50 ms senden, die letzte Stellung aber immer.
        self._unsent = False
        self._send_timer = QTimer(self)
        self._send_timer.setSingleShot(True)
        self._send_timer.setInterval(FADER_SEND_INTERVAL_MS)
        self._send_timer.timeout.connect(self._send_if_needed)

        desk.mixer_changed.connect(self._discard_unsent)
        desk.updated.connect(self.refresh)
        self.refresh()

    def _discard_unsent(self) -> None:
        """Eine Bewegung aus der Simulation darf nicht am echten Pult ankommen."""
        self._send_timer.stop()
        self._unsent = False

    def refresh(self) -> None:
        self.slider.setEnabled(self._desk.is_reachable(self._fader))
        level = self._desk.value(self._fader)
        if level is None:
            self.label.setText("?")
            return
        if not self.slider.isSliderDown() and not self._unsent:
            with QSignalBlocker(self.slider):
                self.slider.setValue(round(level * FADER_STEPS))
            self.label.setText(level_to_text(level))

    def _moved(self, position: int) -> None:
        self.label.setText(level_to_text(position / FADER_STEPS))
        self._unsent = True
        if not self._send_timer.isActive():
            self._send_if_needed()

    def _send_if_needed(self) -> None:
        if self._unsent:
            self._unsent = False
            self._send_timer.start()
            self._desk.set_fader(self._fader, self.slider.value() / FADER_STEPS)


class GroupColumn(QWidget):
    """Eine Gruppe: links der Fader, rechts die Knöpfe für Gruppe und Kanäle."""

    def __init__(self, desk: Desk, group: Group) -> None:
        super().__init__()
        title = QLabel(group.name)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 20px; font-weight: bold;")

        self.fader = GroupFader(desk, group.fader)
        self.group_button = MuteButton(desk, "Gruppe", group.switch)
        self.channel_buttons = {
            channel.number: MuteButton(desk, channel.name, channel.switch, group.switch)
            for channel in group.channels
        }

        buttons = QVBoxLayout()
        buttons.addWidget(self.group_button)
        buttons.addSpacing(12)
        for button in self.channel_buttons.values():
            buttons.addWidget(button)
        buttons.addStretch()

        row = QHBoxLayout()
        row.addWidget(self.fader)
        row.addLayout(buttons, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(title)
        layout.addLayout(row, 1)


class MicPanel(QWidget):
    """Tab "Mikros"."""

    def __init__(self, desk: Desk) -> None:
        super().__init__()
        self._desk = desk
        self.preacher = GroupColumn(desk, PREACHER)
        self.vocals = GroupColumn(desk, VOCALS)
        self.stream_button = MuteButton(desk, STREAM.name, STREAM.switch)
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)

        columns = QHBoxLayout()
        columns.setSpacing(16)
        columns.addWidget(self.preacher, 1)
        columns.addWidget(self.vocals, 1)

        layout = QVBoxLayout(self)
        layout.addLayout(columns, 1)
        layout.addWidget(self.stream_button)
        layout.addWidget(self.status)

        desk.updated.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        if not self._desk.all_reachable:
            self.status.setText(NOT_CONFIRMED)
        elif any(self._desk.is_on(group.switch) is False for group in (PREACHER, VOCALS)):
            self.status.setText("Orange: Kanal ist an, aber die Gruppe ist stumm")
        else:
            self.status.clear()


class CuePanel(QWidget):
    """Tab "Cue": ruft Cues auf und umrandet den am Pult markierten Cue.

    Das Pult meldet nur, welche Zeile in seiner Cue-Liste markiert ist. Wählt
    dort jemand eine Zeile aus, ohne sie aufzurufen, wandert der Rahmen
    trotzdem mit. Den zuletzt geladenen Cue kann man nicht abfragen.
    """

    def __init__(self, desk: Desk) -> None:
        super().__init__()
        self._desk = desk
        self.marked: int | None = -1
        self.buttons: dict[int, QPushButton] = {}
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for cue, name in CUES.items():
            button = QPushButton(name)
            button.setFixedSize(200, 50)
            button.clicked.connect(lambda _=False, cue=cue: desk.go_cue(cue))
            layout.addWidget(button)
            self.buttons[cue] = button
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status)

        desk.updated.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        position = self._desk.value(SHOW_POSITION)
        control = self._desk.value(SHOW_CONTROL)
        shows_cues = control is None or control == SHOW_CONTROL_CUES
        marked = int(position) if position is not None and shows_cues else None

        if marked != self.marked:
            self.marked = marked
            for cue, button in self.buttons.items():
                border = f"border: 4px solid {FRAME}; border-radius: 4px;" if cue == marked else ""
                button.setStyleSheet(f"QPushButton {{ font-size: 25px; {border} }}")

        if not (self._desk.is_reachable(SHOW_POSITION) and self._desk.is_reachable(SHOW_CONTROL)):
            self.status.setText(NOT_CONFIRMED)
        elif not shows_cues:
            self.status.setText("Am Pult ist nicht die Cue-Liste ausgewählt")
        elif marked not in self.buttons:
            self.status.setText("Am Pult ist ein anderer Cue markiert")
        else:
            self.status.clear()


ADDRESSES = (
    *(
        address
        for group in (PREACHER, VOCALS)
        for address in (group.switch, group.fader, *(channel.switch for channel in group.channels))
    ),
    STREAM.switch,
    SHOW_POSITION,
    SHOW_CONTROL,
)
