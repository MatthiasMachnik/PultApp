"""Sucht, lädt und startet neue Fassungen der PultApp.

``update.json`` liegt neben den Programmen und nennt die neueste Fassung. Das
Mischpult ist an nichts davon beteiligt. Installiert wird nur auf Klick.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, Signal

from pultapp import __version__

UPDATE_URL = "https://github.com/MatthiasMachnik/PultApp/releases/latest/download/update.json"
TIMEOUT_S = 15
MAX_INFO_BYTES = 100_000
CHUNK_BYTES = 256 * 1024


class UpdateError(Exception):
    """Fehler mit einer Meldung, die man dem Benutzer zeigen kann."""


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    url: str
    sha256: str
    size: int


def version_key(version: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if match is None:
        raise ValueError(f"Ungültige Versionsnummer: {version}")
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch)


def can_install() -> bool:
    """Nur das installierte Windows-Programm kann sich selbst erneuern."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def _require_https(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" and parts.hostname != "127.0.0.1":
        raise UpdateError("Die Update-Adresse ist nicht sicher (kein https).")


def parse_release(data: bytes) -> Release:
    try:
        info = json.loads(data)
        file = info["windows"]
        release = Release(
            str(info["version"]),
            str(info.get("notes", "")),
            str(file["url"]),
            str(file["sha256"]).lower(),
            int(file["size"]),
        )
        version_key(release.version)
    except (ValueError, KeyError, TypeError) as error:
        raise UpdateError("Die Update-Information ist nicht lesbar.") from error
    _require_https(release.url)
    return release


def _connection_problem(error: OSError) -> str:
    if isinstance(error, urllib.error.HTTPError):
        if error.code == 404:
            return "Zurzeit ist keine Fassung zum Herunterladen freigegeben."
        return (
            f"GitHub antwortet gerade nicht richtig (Fehler {error.code}). Bitte später versuchen."
        )
    return "Keine Verbindung zu GitHub. Bitte prüfe die Internetverbindung."


def find_update(url: str = UPDATE_URL, current: str = __version__) -> Release | None:
    """Liefert die neueste Fassung oder None, wenn diese hier aktuell ist."""
    _require_https(url)
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_S) as response:
            data = response.read(MAX_INFO_BYTES)
    except OSError as error:
        raise UpdateError(_connection_problem(error)) from error
    release = parse_release(data)
    return release if version_key(release.version) > version_key(current) else None


def download(release: Release, folder: Path, progress: Callable[[int], None]) -> Path:
    """Lädt das Setup und prüft es. ``progress`` erhält Prozentwerte."""
    target = folder / f"PultApp-Setup-{release.version}.exe"
    digest = hashlib.sha256()
    done = 0
    try:
        with (
            urllib.request.urlopen(release.url, timeout=TIMEOUT_S) as response,
            target.open("wb") as file,
        ):
            while chunk := response.read(CHUNK_BYTES):
                done += len(chunk)
                if done > release.size:
                    break
                digest.update(chunk)
                file.write(chunk)
                progress(done * 100 // release.size)
    except OSError as error:
        target.unlink(missing_ok=True)
        raise UpdateError(f"Das Update wurde nicht vollständig geladen: {error}") from error
    if done != release.size or digest.hexdigest() != release.sha256:
        target.unlink(missing_ok=True)
        raise UpdateError("Die geladene Datei ist beschädigt. Es wurde nichts installiert.")
    return target


def start_setup(setup: Path, simulation: bool) -> None:
    """Startet das Setup. Danach muss sich die App beenden."""
    # Ohne diesen Zusatz würde die App nach dem Update das echte Pult abfragen.
    mode = "/SIMULATION=1" if simulation else "/SIMULATION=0"
    # Einem Kind von PyInstaller gehören dessen Umgebungsvariablen nicht.
    environment = {k: v for k, v in os.environ.items() if not k.startswith("_PYI")}
    try:
        subprocess.Popen([str(setup), "/SILENT", "/NORESTART", mode], env=environment)
    except OSError as error:
        raise UpdateError(f"Das Setup lässt sich nicht starten: {error}") from error


class Updater(QObject):
    """Erledigt Suche und Download im Hintergrund, damit die Knöpfe bedienbar bleiben."""

    found = Signal(object)  # Release
    up_to_date = Signal()
    progress = Signal(int)
    ready = Signal(object)  # Path
    failed = Signal(str)

    def __init__(self, url: str = UPDATE_URL) -> None:
        super().__init__()
        self._url = url
        self.busy = False

    def check(self) -> None:
        self._run(self._check)

    def download(self, release: Release) -> None:
        self._run(lambda: self._download(release))

    def _run(self, work: Callable[[], None]) -> None:
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=work, daemon=True).start()

    def _check(self) -> None:
        try:
            release = find_update(self._url)
        except UpdateError as error:
            self.busy = False
            self.failed.emit(str(error))
            return
        self.busy = False
        if release is None:
            self.up_to_date.emit()
        else:
            self.found.emit(release)

    def _download(self, release: Release) -> None:
        try:
            folder = Path(tempfile.mkdtemp(prefix="PultApp-Update-"))
            setup = download(release, folder, self.progress.emit)
        except (UpdateError, OSError) as error:
            self.busy = False
            self.failed.emit(str(error))
            return
        self.busy = False
        self.ready.emit(setup)
