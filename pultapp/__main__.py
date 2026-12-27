"""Startpunkt: ``python -m pultapp`` oder ``python -m pultapp --simulation``."""

import argparse
import sys

from PySide6.QtWidgets import QApplication

from pultapp.main_window import MainWindow
from pultapp.mixer import Mixer, OscMixer, SimulatedMixer
from pultapp.settings import AppSettings
from pultapp.theme import apply_dark_theme
from pultapp.update import can_install


def main() -> int:
    parser = argparse.ArgumentParser(prog="pultapp")
    parser.add_argument(
        "--simulation",
        action="store_true",
        help="App bedienen, ohne etwas an das Mischpult zu senden",
    )
    args, qt_args = parser.parse_known_args()

    app = QApplication([sys.argv[0], *qt_args])
    settings = AppSettings()
    simulation = args.simulation or settings.simulation
    if settings.dark_theme:
        apply_dark_theme(app)

    mixer: Mixer
    mixer = SimulatedMixer() if simulation else OscMixer(settings.mixer_ip, settings.mixer_port)

    window = MainWindow(settings, mixer)
    window.show()
    window.desk.start()
    if can_install():
        window.updates.check_quietly()
    if not simulation:
        window.ask_for_missing_ip()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
