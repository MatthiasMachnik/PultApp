"""Analoge Uhr mit dezenter Digitalanzeige."""

from PySide6.QtCore import QPointF, QRectF, Qt, QTime, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

FACE = QColor(30, 30, 30)
RIM = QColor(95, 95, 95)
HANDS = QColor(245, 245, 245)
MINUTE_MARKS = QColor(140, 140, 140)
DIGITAL = QColor(165, 165, 165)


class AnalogClock(QWidget):
    """Zeichnet in einem Feld von 200 x 200 Einheiten um den Mittelpunkt."""

    def __init__(self) -> None:
        super().__init__()
        timer = QTimer(self)
        timer.timeout.connect(self.update)
        timer.start(1000)

    def paintEvent(self, event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            now = QTime.currentTime()
            scale = min(self.width(), self.height()) / 200
            painter.scale(scale, scale)
            right, bottom = self.width() / scale, self.height() / scale
            # In der Ecke wird die Uhrzeit nie von einem Zeiger verdeckt.
            self._draw_text(
                painter, now.toString("hh:mm"), QPointF(right - 21, bottom - 9), 12, DIGITAL
            )
            painter.translate(right / 2, bottom / 2)
            self._draw(painter, now)

    def _draw(self, painter: QPainter, now: QTime) -> None:
        painter.setPen(QPen(RIM, 1.5))
        painter.setBrush(FACE)
        painter.drawEllipse(QPointF(0, 0), 97, 97)
        self._draw_marks(painter)
        self._draw_numbers(painter)

        minutes = now.minute() + now.second() / 60
        self._draw_hand(painter, 30 * (now.hour() % 12 + minutes / 60), 42, 7, HANDS)
        self._draw_hand(painter, 6 * minutes, 61, 4.5, HANDS)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(HANDS)
        painter.drawEllipse(QPointF(0, 0), 5, 5)

    @staticmethod
    def _draw_marks(painter: QPainter) -> None:
        for minute in range(60):
            is_hour = minute % 5 == 0
            painter.save()
            painter.rotate(6 * minute)
            painter.setPen(QPen(HANDS, 2.5) if is_hour else QPen(MINUTE_MARKS, 0.8))
            painter.drawLine(QPointF(0, -92), QPointF(0, -85 if is_hour else -89))
            painter.restore()

    def _draw_numbers(self, painter: QPainter) -> None:
        for hour in range(1, 13):
            painter.save()
            painter.rotate(30 * hour)
            painter.translate(0, -73)
            painter.rotate(-30 * hour)
            self._draw_text(painter, str(hour), QPointF(0, 0), 17, HANDS)
            painter.restore()

    @staticmethod
    def _draw_text(painter: QPainter, text: str, center: QPointF, size: int, color: QColor) -> None:
        font = QFont(painter.font())
        font.setPixelSize(size)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(color)
        box = QRectF(center.x() - 40, center.y() - 15, 80, 30)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    @staticmethod
    def _draw_hand(
        painter: QPainter,
        angle: float,
        length: float,
        width: float,
        color: QColor,
    ) -> None:
        painter.save()
        painter.rotate(angle)
        painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(0, 0), QPointF(0, -length))
        painter.restore()
