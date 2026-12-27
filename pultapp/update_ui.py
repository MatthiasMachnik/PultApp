"""Meldungen und Rückfragen rund um Updates."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMainWindow, QMessageBox, QPushButton

from pultapp import __version__
from pultapp.update import Release, UpdateError, Updater, can_install, start_setup

TITLE = "PultApp Update"


class UpdateControl(QObject):
    """Sucht beim Start leise und zeigt einen Knopf, wenn es etwas Neues gibt."""

    def __init__(
        self, window: QMainWindow, is_simulation: Callable[[], bool], updater: Updater
    ) -> None:
        super().__init__(window)
        self._window = window
        self._is_simulation = is_simulation
        self._updater = updater
        self._release: Release | None = None
        self._quiet = True

        self.button = QPushButton()
        self.button.hide()
        self.button.clicked.connect(self.offer)
        window.statusBar().addPermanentWidget(self.button)

        updater.found.connect(self._found)
        updater.up_to_date.connect(self._up_to_date)
        updater.failed.connect(self._failed)
        updater.progress.connect(lambda percent: self._show(f"Update wird geladen: {percent} %"))
        updater.ready.connect(self._install)

    def check_quietly(self) -> None:
        self._quiet = True
        self._updater.check()

    def check(self) -> None:
        self._quiet = False
        self._updater.check()

    def offer(self) -> None:
        release = self._release
        if release is None or self._updater.busy:
            return
        text = f"Version {release.version} ist verfügbar. Installiert ist {__version__}."
        if release.notes:
            text += f"\n\n{release.notes}"
        if not can_install():
            text += "\n\nInstallieren kann nur das fertige Windows-Programm."
            QMessageBox.information(self._window, TITLE, text)
            return
        text += (
            "\n\nDie App schließt sich dafür kurz und startet danach neu. "
            "Das Mischpult läuft unverändert weiter.\n\nJetzt installieren?"
        )
        answer = QMessageBox.question(self._window, TITLE, text)
        if answer == QMessageBox.StandardButton.Yes:
            self._quiet = False
            self.button.setEnabled(False)
            self._updater.download(release)

    def _show(self, text: str) -> None:
        self.button.setText(text)
        self.button.show()

    def _found(self, release: Release) -> None:
        self._release = release
        self._show(f"Update {release.version} verfügbar")
        if not self._quiet:
            self.offer()

    def _up_to_date(self) -> None:
        if not self._quiet:
            QMessageBox.information(self._window, TITLE, f"Version {__version__} ist aktuell.")

    def _failed(self, reason: str) -> None:
        self.button.setEnabled(True)
        if self._release is not None:
            self._show(f"Update {self._release.version} verfügbar")
        # Ohne Internet soll die App beim Start nicht mit Meldungen stören.
        if not self._quiet:
            QMessageBox.warning(self._window, TITLE, reason)

    def _install(self, setup: Path) -> None:
        try:
            start_setup(setup, self._is_simulation())
        except UpdateError as error:
            self._failed(str(error))
        else:
            self._window.close()
