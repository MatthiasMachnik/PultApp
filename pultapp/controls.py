"""Bedienelemente für das Mischpult."""

from PySide6.QtCore import QEvent, QPointF, QRectF, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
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
from pultapp.show import CUES, PULPIT, STREAM, Group, Layout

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

    def __init__(self, desk: Desk, layout: Layout) -> None:
        self.pulpit_group = layout.pulpit_group
        super().__init__(desk, "Pult-Mikro", PULPIT.switch, self.pulpit_group.switch)

    def text_for(self, color: str) -> str:
        endings = {GREEN: " AN", RED: " STUMM", ORANGE: " an, Gruppe stumm", GRAY: ""}
        return self._label + endings[color]

    def _toggle(self) -> None:
        if self._shown_on is not None and self._group_muted:
            self._desk.unmute_group_for(self.pulpit_group, PULPIT)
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


def db_to_level(db: float) -> float:
    """Umkehrung von ``level_to_text`` ab -60 dB."""
    if db >= -10:
        return (db + 30) / 40
    if db >= -30:
        return (db + 50) / 80
    return (db + 70) / 160


class FaderSlider(QSlider):
    """Fader im Stil des X32. Die weiße Linie der Kappe liegt genau auf der Stellung.

    Die Kappe springt nie zum Mauszeiger, sondern folgt nur dessen Bewegung. Ein
    einfacher Klick und das Mausrad verstellen deshalb nichts. Ein Doppelklick
    stellt den Fader auf 0 dB.
    """

    CAP_WIDTH = 38
    CAP_HEIGHT = 66
    SCALE_WIDTH = 24
    SCALE = (10, 5, 0, -5, -10, -20, -30, -40, -50, -60)

    def __init__(self) -> None:
        super().__init__(Qt.Orientation.Vertical)
        self.setRange(0, FADER_STEPS)
        self.setFixedWidth(self.SCALE_WIDTH + self.CAP_WIDTH + 22)
        self.setMinimumHeight(200)
        self._grab_y: float | None = None
        self._grab_value = 0
        self._dragging = False

    def _travel(self) -> int:
        return max(1, self.height() - self.CAP_HEIGHT)

    def position_y(self, level: float) -> float:
        """Höhe der Mittellinie für eine Stellung zwischen 0 und 1."""
        return self.CAP_HEIGHT / 2 + (1 - level) * self._travel()

    # Bedienung

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._grab_y = event.position().y()
            self._grab_value = self.value()
            self._dragging = False
            self.setSliderDown(True)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._grab_y is None:
            return
        distance = self._grab_y - event.position().y()
        if not self._dragging:
            # Ein leichtes Zittern beim Klicken zählt nicht als Ziehen.
            if abs(distance) < QApplication.startDragDistance() / 2:
                return
            self._dragging = True
            self._grab_y = event.position().y()
            return
        self.setValue(self._grab_value + round(distance / self._travel() * FADER_STEPS))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._release()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setValue(round(db_to_level(0) * FADER_STEPS))

    def changeEvent(self, event: QEvent) -> None:
        # Reißt die Verbindung beim Ziehen ab, bleibt der Fader stehen.
        if event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._release()
        super().changeEvent(event)

    def _release(self) -> None:
        self._grab_y = None
        self._dragging = False
        self.setSliderDown(False)

    # Zeichnen

    def paintEvent(self, event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            center = self.SCALE_WIDTH + (self.width() - self.SCALE_WIDTH) / 2
            self._draw_scale(painter, center)
            self._draw_cap(painter, center, self.position_y(self.value() / FADER_STEPS))

    def _draw_scale(self, painter: QPainter, center: float) -> None:
        font = QFont(painter.font())
        font.setPixelSize(11)
        painter.setFont(font)
        marks = [(str(abs(db)), db_to_level(db), db == 0) for db in self.SCALE]
        for text, level, is_zero in [*marks, ("∞", 0.0, False)]:
            y = self.position_y(level)
            painter.setPen(QPen(QColor("#f5f5f5" if is_zero else "#8c8c8c"), 2 if is_zero else 1))
            painter.drawLine(QPointF(center - 24, y), QPointF(center - 8, y))
            painter.drawLine(QPointF(center + 8, y), QPointF(center + 24, y))
            box = QRectF(0, y - 8, self.SCALE_WIDTH - 5, 16)
            painter.drawText(box, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, text)

        painter.setPen(QPen(QColor("#5f5f5f"), 1))
        painter.setBrush(QColor("#0c0c0c"))
        top, bottom = self.position_y(1), self.position_y(0)
        painter.drawRoundedRect(QRectF(center - 3, top - 4, 6, bottom - top + 8), 3, 3)

    def _draw_cap(self, painter: QPainter, center: float, y: float) -> None:
        width, height = self.CAP_WIDTH, self.CAP_HEIGHT
        cap = QRectF(center - width / 2, y - height / 2 + 1, width, height - 2)
        # Die Kappe ist zur Mitte hin eingewölbt.
        shading = QLinearGradient(cap.topLeft(), cap.bottomLeft())
        colors = ("#6e6e6e", "#4a4a4a", "#1c1c1c", "#3c3c3c", "#2a2a2a")
        for stop, color in zip((0.0, 0.12, 0.48, 0.88, 1.0), colors, strict=True):
            shading.setColorAt(stop, QColor(color))
        painter.setPen(QPen(QColor("#050505"), 1))
        painter.setBrush(shading)
        painter.drawRoundedRect(cap, 4, 4)

        for offset in (10, 16, 22):
            for side in (-1, 1):
                groove = y + side * offset
                painter.setPen(QPen(QColor("#0e0e0e"), 1.5))
                painter.drawLine(QPointF(cap.left() + 4, groove), QPointF(cap.right() - 4, groove))
                painter.setPen(QPen(QColor("#707070"), 0.7))
                painter.drawLine(
                    QPointF(cap.left() + 4, groove + 1.4), QPointF(cap.right() - 4, groove + 1.4)
                )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff" if self.isEnabled() else "#8c8c8c"))
        painter.drawRect(QRectF(cap.left() + 1, y - 1.5, width - 2, 3))


class DeskFader(QWidget):
    """Fader für einen Pegel am Pult, zum Beispiel für eine Gruppe.

    Er ist gesperrt, solange die Stellung am Pult nicht bekannt ist. Sonst
    könnte die erste Bewegung die Lautstärke springen lassen.
    """

    def __init__(self, desk: Desk, fader: str | None) -> None:
        super().__init__()
        self._desk = desk
        self._fader = fader
        self._fixed = False
        self.slider = FaderSlider()
        self.slider.setSingleStep(5)
        self.slider.setPageStep(25)  # etwa 1 dB im oberen Bereich
        self.slider.valueChanged.connect(self._moved)
        self.label = QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setFixedWidth(self.slider.width())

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

    def set_address(self, fader: str | None) -> None:
        """Steuert ab jetzt einen anderen Pegel, oder keinen."""
        if fader == self._fader:
            return
        # Die alte Stellung darf nicht beim neuen Kanal ankommen.
        self._discard_unsent()
        self._fader = fader
        self.slider.setEnabled(False)
        with QSignalBlocker(self.slider):
            self.slider.setValue(0)
        self.refresh()

    def set_fixed(self, fixed: bool) -> None:
        """Sperrt den Fader, wenn es am Pult hier keinen Pegel gibt."""
        if fixed != self._fixed:
            self._fixed = fixed
            self.refresh()

    def refresh(self) -> None:
        if self._fixed:
            self.slider.setEnabled(False)
            self.label.setText("fest")
            return
        if self._fader is None:
            self.slider.setEnabled(False)
            self.label.clear()
            return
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
        if self._unsent and self._fader is not None:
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

        self.fader = DeskFader(desk, group.fader)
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

    def __init__(self, desk: Desk, layout: Layout) -> None:
        super().__init__()
        self._desk = desk
        self._groups = (layout.preacher, layout.vocals)
        self.preacher = GroupColumn(desk, layout.preacher)
        self.vocals = GroupColumn(desk, layout.vocals)
        self.stream_button = MuteButton(desk, STREAM.name, STREAM.switch)
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)

        columns = QHBoxLayout()
        columns.setSpacing(16)
        columns.addWidget(self.preacher, 1)
        columns.addWidget(self.vocals, 1)

        box = QVBoxLayout(self)
        box.addLayout(columns, 1)
        box.addWidget(self.stream_button)
        box.addWidget(self.status)

        desk.updated.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        if not self._desk.all_reachable:
            self.status.setText(NOT_CONFIRMED)
        elif any(self._desk.is_on(group.switch) is False for group in self._groups):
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


def addresses(layout: Layout) -> tuple[str, ...]:
    """Alles, was die App immer abfragt. Dazu kommt der gerade sichtbare Monitor."""
    return (
        *(
            address
            for group in (layout.preacher, layout.vocals, layout.pulpit_group)
            for address in (
                group.switch,
                group.fader,
                *(channel.switch for channel in group.channels),
            )
        ),
        STREAM.switch,
        SHOW_POSITION,
        SHOW_CONTROL,
    )
