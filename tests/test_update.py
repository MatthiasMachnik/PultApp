import hashlib
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox

from pultapp import __version__, update, update_ui
from pultapp.main_window import MainWindow
from pultapp.mixer import SimulatedMixer
from pultapp.update import UpdateError, Updater, download, find_update, parse_release, version_key

SETUP = b"MZ" + b"setup" * 1000


@pytest.fixture
def server():
    files = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            data = files.get(self.path)
            self.send_response(200 if data is not None else 404)
            self.end_headers()
            self.wfile.write(data or b"")

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    http.files = files
    http.url = f"http://127.0.0.1:{http.server_port}"
    yield http
    http.shutdown()
    http.server_close()


def publish(server, version, setup=SETUP, **changes):
    info = {
        "url": f"{server.url}/setup.exe",
        "sha256": hashlib.sha256(SETUP).hexdigest(),
        "size": len(SETUP),
    }
    server.files["/setup.exe"] = setup
    server.files["/update.json"] = json.dumps(
        {"version": version, "notes": "Neu: Test", "windows": info | changes}
    ).encode()
    return f"{server.url}/update.json"


def wait_until(app, condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "Zeit abgelaufen"
        app.processEvents()
        time.sleep(0.005)


def test_versions_compare_as_numbers():
    assert version_key("2.10.0") > version_key("2.9.9")


def test_newer_release_is_found(server):
    assert find_update(publish(server, "99.0.0")).version == "99.0.0"


@pytest.mark.parametrize("version", [__version__, "1.0.0"])
def test_same_or_older_release_is_ignored(server, version):
    assert find_update(publish(server, version)) is None


def test_missing_file_is_reported(server):
    with pytest.raises(UpdateError, match="keine Fassung zum Herunterladen"):
        find_update(f"{server.url}/update.json")


def test_missing_connection_is_reported(server):
    server.shutdown()
    server.server_close()
    with pytest.raises(UpdateError, match="Internetverbindung"):
        find_update(f"{server.url}/update.json")


@pytest.mark.parametrize("data", [b"", b"[]", b"{}", b'{"version": "neu", "windows": {}}'])
def test_unreadable_information_is_reported(data):
    with pytest.raises(UpdateError):
        parse_release(data)


def test_insecure_address_is_refused():
    with pytest.raises(UpdateError):
        find_update("http://example.com/update.json")


def test_download_is_verified(server, tmp_path):
    release = find_update(publish(server, "99.0.0"))
    steps = []
    assert download(release, tmp_path, steps.append).read_bytes() == SETUP
    assert steps[-1] == 100


@pytest.mark.parametrize("setup", [SETUP[:-1], SETUP + b"x", b"XX" + SETUP[2:]])
def test_damaged_download_is_removed(server, tmp_path, setup):
    release = find_update(publish(server, "99.0.0", setup=setup))
    with pytest.raises(UpdateError):
        download(release, tmp_path, lambda _: None)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("simulation", "expected"), [(True, "1"), (False, "0")])
def test_setup_keeps_the_mode(monkeypatch, simulation, expected):
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda command, **_: calls.append(command))
    update.start_setup(Path("setup.exe"), simulation)
    assert calls == [["setup.exe", "/SILENT", "/NORESTART", f"/SIMULATION={expected}"]]


def make_control(monkeypatch, settings, url):
    window = MainWindow(settings, SimulatedMixer())
    control = update_ui.UpdateControl(window, lambda: True, Updater(url))
    shown = []
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, lambda *args: shown.append(args[-1]))
    return window, control, shown


def test_quiet_check_only_shows_button(app, settings, server, monkeypatch):
    _window, control, shown = make_control(monkeypatch, settings, publish(server, "99.0.0"))
    control.check_quietly()
    wait_until(app, lambda: control.button.text())
    assert control.button.text() == "Update 99.0.0 verfügbar"
    assert shown == []


def test_quiet_check_ignores_missing_internet(app, settings, server, monkeypatch):
    _window, control, shown = make_control(monkeypatch, settings, f"{server.url}/fehlt.json")
    control.check_quietly()
    wait_until(app, lambda: not control._updater.busy)
    app.processEvents()
    assert shown == [] and control.button.isHidden()


def test_manual_check_reports_result(app, settings, server, monkeypatch):
    _window, control, shown = make_control(monkeypatch, settings, publish(server, __version__))
    control.check()
    wait_until(app, lambda: shown)
    assert "aktuell" in shown[0]


@pytest.mark.parametrize("answer", ["Yes", "No"])
def test_install_only_after_yes(app, settings, server, monkeypatch, answer):
    window, control, _shown = make_control(monkeypatch, settings, publish(server, "99.0.0"))
    started = []
    monkeypatch.setattr(update_ui, "can_install", lambda: True)
    monkeypatch.setattr(update_ui, "start_setup", lambda *args: started.append(args))
    button = getattr(QMessageBox.StandardButton, answer)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: button)
    window.show()
    control.check()
    wait_until(app, lambda: control.button.text() and not control._updater.busy)
    if answer == "No":
        app.processEvents()
        assert started == [] and window.isVisible()
    else:
        wait_until(app, lambda: started)
        assert started[0][0].read_bytes() == SETUP
        assert started[0][1] is True
        assert not window.isVisible()


def test_update_json_tool(tmp_path):
    (tmp_path / "PultApp-Setup.exe").write_bytes(SETUP)
    (tmp_path / "PultApp.apk").write_bytes(b"apk")
    target = tmp_path / "update.json"
    tool = Path(__file__).parent.parent / "tools" / "make_update_json.py"
    subprocess.run(
        [sys.executable, tool, "https://example.com/v1/", "Größer", tmp_path / "PultApp-Setup.exe",
         tmp_path / "PultApp.apk", target],
        check=True,
    )  # fmt: skip
    release = parse_release(target.read_bytes())
    assert release.version == __version__
    assert release.url == "https://example.com/v1/PultApp-Setup.exe"
    assert json.loads(target.read_text("utf-8"))["android"]["size"] == 3
