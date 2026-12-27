"""Hauptfenster mit Menü und Tabs."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from pultapp import RELEASE_DATE, __version__
from pultapp.clock import AnalogClock
from pultapp.controls import ADDRESSES, CuePanel, MicPanel, PulpitMicButton
from pultapp.desk import Desk
from pultapp.mixer import Mixer, OscMixer, SimulatedMixer
from pultapp.settings import AppSettings, is_valid_ip
from pultapp.update import Updater
from pultapp.update_ui import UpdateControl

ICON = Path(__file__).parent / "resources" / "mixer.ico"
# Die Android-App zeigt dieselben Texte.
HELP = Path(__file__).parent / "help"
ORANGE_TEXT = "#ffa040"


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings, mixer: Mixer) -> None:
        super().__init__()
        self._settings = settings

        self.setWindowIcon(QIcon(str(ICON)))
        self.resize(settings.window_size)
        self.move(settings.window_position)

        self.desk = Desk(mixer, ADDRESSES)
        self.desk.send_failed.connect(self._show_send_error)
        self.desk.send_succeeded.connect(self.statusBar().clearMessage)

        self.mic_button = PulpitMicButton(self.desk)
        self.mic_panel = MicPanel(self.desk)
        self.cue_panel = CuePanel(self.desk)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("QTabBar { font-size: 20px; }")
        self.tabs.addTab(AnalogClock(), "Uhr")
        self.tabs.addTab(self.mic_panel, "Mikros")
        self.tabs.addTab(self.cue_panel, "Cue")

        # Der Mikro-Knopf liegt unter den Tabs und ist deshalb immer sichtbar.
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addWidget(self.tabs)
        layout.addWidget(self.mic_button)
        self.setCentralWidget(content)

        self.updates = UpdateControl(self, lambda: self.desk.simulated, Updater())
        self.simulation_label = QLabel("SIMULATION: Nichts geht an das Pult")
        self.simulation_label.setStyleSheet(f"color: {ORANGE_TEXT}; font-weight: bold;")
        self.statusBar().addPermanentWidget(self.simulation_label)
        self._create_menu()
        self._show_mode()

    def _create_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&Datei")
        file_menu.addAction("&Beenden", self.close)

        settings_menu = self.menuBar().addMenu("&Einstellungen")
        settings_menu.addAction("&Mischpult...", "Ctrl+M", self._edit_mixer)
        self.mode_action = settings_menu.addAction("", self._switch_mode)

        help_menu = self.menuBar().addMenu("&Hilfe")
        help_menu.addAction(
            "&Bedienung...", "F1", lambda: self.show_help("Bedienung", "bedienung.html")
        )
        help_menu.addAction(
            "&Keine Verbindung?", lambda: self.show_help("Keine Verbindung?", "verbindung.html")
        )
        help_menu.addSeparator()
        help_menu.addAction("Nach &Updates suchen...", self.updates.check)
        help_menu.addAction("&Über PultApp...", self._show_about)

    def _show_mode(self) -> None:
        simulated = self.desk.simulated
        self.setWindowTitle("PultApp (SIMULATION)" if simulated else "PultApp")
        self.simulation_label.setVisible(simulated)
        self.mode_action.setText(
            "Mit dem Pult &verbinden..." if simulated else "Zur &Simulation wechseln"
        )

    def _switch_mode(self) -> None:
        if not self.desk.simulated:
            self.set_simulation(True)
            return
        answer = QMessageBox.question(
            self,
            "Mit dem Pult verbinden",
            "Danach wirkt jeder Knopf und jeder Fader sofort am echten Mischpult.\n\n"
            "Jetzt verbinden?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.ask_for_missing_ip()
        if self._settings.mixer_ip:
            self.set_simulation(False)

    def set_simulation(self, on: bool) -> None:
        """Wechselt sofort und merkt sich die Wahl für den nächsten Start."""
        self._settings.simulation = on
        if on:
            self.desk.set_mixer(SimulatedMixer())
        else:
            self.desk.set_mixer(OscMixer(self._settings.mixer_ip, self._settings.mixer_port))
        self.statusBar().clearMessage()
        self._show_mode()

    def _show_send_error(self, reason: str) -> None:
        self.statusBar().showMessage(f"Befehl nicht gesendet: {reason}")

    def _edit_mixer(self) -> None:
        self._ask_for_ip("IP-Adresse des Mischpults:")

    def ask_for_missing_ip(self) -> None:
        """Fragt beim ersten Öffnen nach dem Pult. Bis dahin sendet die App nichts."""
        if not self._settings.mixer_ip:
            self._ask_for_ip(
                "Welche IP-Adresse hat das Mischpult?\n"
                "Sie wird nur auf diesem Gerät gespeichert. Ab dann ist die App mit dem Pult "
                "verbunden.\nSpäter ändern: Einstellungen > Mischpult"
            )

    def _ask_for_ip(self, label: str) -> None:
        text, ok = QInputDialog.getText(
            self,
            "Mischpult Einstellungen",
            label,
            QLineEdit.EchoMode.Normal,
            self._settings.mixer_ip,
        )
        if ok:
            self.change_mixer_ip(text.strip())

    def change_mixer_ip(self, ip: str) -> None:
        """Speichert die Adresse. Ab jetzt gehen Befehle und Abfragen dorthin."""
        if not is_valid_ip(ip):
            QMessageBox.warning(
                self, "Mischpult Einstellungen", f"„{ip}“ ist keine gültige IP-Adresse."
            )
            return
        self._settings.mixer_ip = ip
        self.desk.set_address(ip, self._settings.mixer_port)

    def show_help(self, title: str, file: str) -> None:
        dialog = QDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle(title)
        dialog.resize(520, 560)
        text = QTextBrowser()
        text.setStyleSheet("font-size: 15px;")
        text.setHtml((HELP / file).read_text("utf-8"))
        QVBoxLayout(dialog).addWidget(text)
        # Nicht modal, damit die Knöpfe dahinter bedienbar bleiben.
        dialog.show()

    def _show_about(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("PultApp Info")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(f"Version: {__version__}")
        box.setInformativeText(
            f"Erstellt: {RELEASE_DATE}\n\n"
            "Entwickler: Matthias Machnik\n"
            "Entwickelt für: Versammlung bibelgläubiger Christen in Nieste n.e.V."
        )
        box.exec()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.desk.stop()
        self._settings.window_size = self.size()
        self._settings.window_position = self.pos()
        super().closeEvent(event)
