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
    # Die Simulation hat eigene Einstellungen und ändert die echten nicht.
    settings = AppSettings("Simulation" if args.simulation else "Settings")
    if settings.dark_theme:
        apply_dark_theme(app)

    mixer: Mixer
    if args.simulation:
        mixer = SimulatedMixer()
    else:
        mixer = OscMixer(settings.mixer_ip, settings.mixer_port)

    window = MainWindow(settings, mixer)
    window.show()
    window.desk.start()
    if can_install():
        window.updates.check_quietly()
    if not args.simulation:
        window.ask_for_missing_ip()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
