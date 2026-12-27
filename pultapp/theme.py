"""Dunkles Design."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


def apply_dark_theme(app: QApplication) -> None:
    app.setStyle("Fusion")

    background = QColor(53, 53, 53)
    accent = QColor(42, 130, 218)
    white = Qt.GlobalColor.white
    black = Qt.GlobalColor.black
    role = QPalette.ColorRole

    palette = QPalette()
    palette.setColor(role.Window, background)
    palette.setColor(role.WindowText, white)
    palette.setColor(role.Base, QColor(25, 25, 25))
    palette.setColor(role.AlternateBase, background)
    palette.setColor(role.ToolTipBase, black)
    palette.setColor(role.ToolTipText, white)
    palette.setColor(role.Text, white)
    palette.setColor(role.Button, background)
    palette.setColor(role.ButtonText, white)
    palette.setColor(role.BrightText, Qt.GlobalColor.red)
    palette.setColor(role.Link, accent)
    palette.setColor(role.Highlight, accent)
    palette.setColor(role.HighlightedText, black)
    app.setPalette(palette)
