import socket
import struct
import sys
import time

import pytest
from PySide6.QtCore import QPoint, QPointF, QSize, Qt, QTime
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog, QMessageBox, QTextBrowser

from pultapp import __main__ as main_module
from pultapp import clock as clock_module
from pultapp import desk as desk_module
from pultapp.controls import GRAY, GREEN, ORANGE, RED, FaderSlider, db_to_level, level_to_text
from pultapp.main_window import ICON, MainWindow
from pultapp.mixer import SHOW_CONTROL, SHOW_POSITION, OscMixer, SimulatedMixer
from pultapp.settings import is_valid_ip
from pultapp.show import CUES, PREACHER, STREAM, VOCALS
from tests.simulated_x32 import (
    CHANNEL_NAMES,
    CUE_NAMES,
    DCA_CHANNELS,
    DCA_NAMES,
    SimulatedX32,
)

PULPIT = "/ch/01/mix/on"


@pytest.fixture
def window(settings, x32):
    return MainWindow(settings, OscMixer(x32.ip, x32.port))


def run_app(app, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)


def refresh(window, x32):
    window.desk.request_all()
    x32.answer_queries()
    time.sleep(0.02)
    window.desk.read_replies()


def fail(*_):
    raise OSError("Netzwerk nicht erreichbar")


# Belegung


def test_layout_matches_mixer_backup():
    plain = str.maketrans({"Ü": "Ue", "ü": "ue"})
    for group in (PREACHER, VOCALS):
        assert group.name == DCA_NAMES[group.dca]
        assert [c.number for c in group.channels] == DCA_CHANNELS[group.dca]
        for channel in group.channels:
            assert channel.name.translate(plain) == CHANNEL_NAMES[channel.number]
    assert STREAM.name == DCA_NAMES[STREAM.dca]
    assert all(CUE_NAMES[cue] == name for cue, name in CUES.items())


def test_repeated_cues_call_their_own_line(window, x32):
    window.cue_panel.buttons[7].click()
    assert x32.receive() == ("/-action/gocue", 7)
    window.cue_panel.buttons[8].click()
    assert x32.receive() == ("/-action/gocue", 8)
    assert window.cue_panel.marked == 8


def test_tabs(window):
    titles = [window.tabs.tabText(i) for i in range(window.tabs.count())]
    assert titles == ["Uhr", "Mikros", "Cue", "Monitor Keyb", "Monitor Pult", "Monitor Key2"]


# Was gesendet wird


def test_guard_blocks_real_mixer(app):
    with pytest.raises(RuntimeError):
        OscMixer("192.0.2.1", 10023).go_cue(0)


def test_window_without_monitoring_sends_nothing(app, window, x32):
    window.show()
    for index in range(window.tabs.count()):
        window.tabs.setCurrentIndex(index)
        app.processEvents()
    window.close()
    assert x32.is_silent()


def test_monitoring_only_queries_and_stops_on_close(app, window, x32):
    window.show()
    window.desk.start()
    assert sorted(x32.answer_queries()) == sorted(x32.values)
    run_app(app, 0.3)
    assert x32.is_silent()
    window.close()
    run_app(app, 1.2)
    assert x32.is_silent()


def test_bytes_on_the_wire(x32):
    mixer = OscMixer(x32.ip, x32.port)
    mixer.set_on("/dca/1/on", False)
    assert x32.receive_raw() == b"/dca/1/on\0\0\0,s\0\0OFF\0"
    mixer.go_cue(5)
    assert x32.receive_raw() == b"/-action/gocue\0\0,i\0\0\0\0\0\x05"
    mixer.set_fader("/dca/1/fader", 0.5)
    assert x32.receive_raw() == b"/dca/1/fader\0\0\0\0,f\0\0\x3f\0\0\0"
    mixer.request("/dca/1/fader")
    assert x32.receive_raw() == b"/dca/1/fader\0\0\0\0"


# Mute-Knöpfe


def test_every_mute_button_controls_its_own_switch(window, x32):
    panel = window.mic_panel
    expected = {
        "/dca/1/on": panel.preacher.group_button,
        "/dca/2/on": panel.vocals.group_button,
        "/dca/8/on": panel.stream_button,
    }
    for column in (panel.preacher, panel.vocals):
        for number, button in column.channel_buttons.items():
            expected[f"/ch/{number:02}/mix/on"] = button
    assert len(expected) == 9

    refresh(window, x32)
    for switch, button in expected.items():
        button.click()
        assert x32.receive() == (switch, "OFF")
        assert button.color == RED
        button.click()
        assert x32.receive() == (switch, "ON")
    assert x32.is_silent()


def test_state_is_unknown_until_mixer_answers(window, x32):
    button = window.mic_panel.vocals.channel_buttons[4]
    assert (button.color, button.text()) == (GRAY, "Gesangleiter ?")
    x32.values["/ch/04/mix/on"] = 0
    refresh(window, x32)
    assert (button.color, button.text()) == (RED, "Gesangleiter")
    assert window.mic_panel.status.text() == ""


def test_first_click_with_unknown_state_mutes(window, x32):
    window.mic_button.click()
    assert x32.receive() == (PULPIT, "OFF")


def test_muted_at_the_mixer_is_unmuted_by_one_click(window, x32):
    x32.values[PULPIT] = 0
    refresh(window, x32)
    assert (window.mic_button.color, window.mic_button.text()) == (RED, "Pult-Mikro STUMM")
    window.mic_button.click()
    assert x32.receive() == (PULPIT, "ON")


def test_both_pulpit_buttons_always_agree(window, x32):
    refresh(window, x32)
    in_tab = window.mic_panel.preacher.channel_buttons[1]
    window.mic_button.click()
    assert window.mic_button.color == in_tab.color == RED
    in_tab.click()
    assert window.mic_button.color == in_tab.color == GREEN


def test_muted_group_turns_its_channels_orange(window, x32):
    x32.values["/dca/1/on"] = 0
    x32.values["/ch/02/mix/on"] = 0
    refresh(window, x32)
    colors = [b.color for b in window.mic_panel.preacher.channel_buttons.values()]
    assert colors == [ORANGE, RED, ORANGE]
    assert window.mic_button.text() == "Pult-Mikro an, Gruppe stumm"
    assert {b.color for b in window.mic_panel.vocals.channel_buttons.values()} == {GREEN}
    assert "Orange" in window.mic_panel.status.text()


def answer_open_queries(x32):
    """Beantwortet, was gerade ansteht, und liefert die Befehle dazwischen."""
    commands = []
    x32._socket.settimeout(0.05)
    while True:
        try:
            data, x32.client = x32._socket.recvfrom(1024)
        except TimeoutError:
            return commands
        address = data.split(b"\0")[0].decode()
        if b"," in data:
            commands.append((address, data.rstrip(b"\0").split(b"\0")[-1].decode()))
        else:
            x32.reply(data + b",i\0\0" + struct.pack(">i", x32.values[address]))


def click_orange(window, x32, applied=("/ch/02/mix/on", "/ch/03/mix/on")):
    """Klickt auf den orangen Knopf. Das Pult führt nur die Mutes in ``applied`` aus."""
    x32.values["/dca/1/on"] = 0
    refresh(window, x32)
    assert window.mic_button.color == ORANGE
    window.mic_button.click()
    mutes = answer_open_queries(x32)
    assert mutes == [("/ch/02/mix/on", "OFF"), ("/ch/03/mix/on", "OFF")]
    x32.values |= dict.fromkeys(applied, 0)


def wait_for_commands(window, x32, seconds):
    commands = []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and not commands:
        window.desk.read_replies()
        commands = answer_open_queries(x32)
    return commands


def test_orange_mic_button_mutes_others_then_unmutes_the_group(window, x32):
    click_orange(window, x32)
    assert wait_for_commands(window, x32, 1.5) == [("/dca/1/on", "ON")]
    assert window.mic_button.color == GREEN
    buttons = window.mic_panel.preacher.channel_buttons
    assert [b.color for b in buttons.values()] == [GREEN, RED, RED]


def test_red_mic_button_with_muted_group_goes_straight_to_green(window, x32):
    x32.values |= {"/dca/1/on": 0, PULPIT: 0}
    refresh(window, x32)
    assert window.mic_button.color == RED
    window.mic_button.click()
    assert answer_open_queries(x32) == [("/ch/02/mix/on", "OFF"), ("/ch/03/mix/on", "OFF")]
    x32.values |= {"/ch/02/mix/on": 0, "/ch/03/mix/on": 0}
    # Der Kanal geht vor der Gruppe an, beide erst nach der Bestätigung.
    assert wait_for_commands(window, x32, 1.5) == [(PULPIT, "ON"), ("/dca/1/on", "ON")]
    assert window.mic_button.color == GREEN


def test_red_mic_button_opens_nothing_if_a_mute_is_lost(window, x32):
    x32.values |= {"/dca/1/on": 0, PULPIT: 0}
    refresh(window, x32)
    window.mic_button.click()
    answer_open_queries(x32)
    assert wait_for_commands(window, x32, desk_module.UNMUTE_TIMEOUT_S + 0.5) == []
    assert window.mic_button.color == RED


def test_red_mic_button_with_open_group_only_unmutes_its_channel(window, x32):
    x32.values[PULPIT] = 0
    refresh(window, x32)
    window.mic_button.click()
    assert x32.receive() == (PULPIT, "ON")
    assert x32.is_silent()


def test_group_stays_muted_if_a_mute_is_lost(window, x32):
    click_orange(window, x32, applied=("/ch/02/mix/on",))
    assert wait_for_commands(window, x32, desk_module.UNMUTE_TIMEOUT_S + 0.5) == []
    assert window.mic_button.color == ORANGE
    assert "Gruppe bleibt stumm" in window.statusBar().currentMessage()


@pytest.mark.parametrize("switch", ["/ch/01/mix/on", "/ch/02/mix/on", "/dca/1/on"])
def test_other_click_cancels_the_unmute(window, x32, switch):
    click_orange(window, x32)
    window.desk.set_on(switch, False)
    assert answer_open_queries(x32) == [(switch, "OFF")]
    assert wait_for_commands(window, x32, 0.8) == []


def test_orange_channel_button_still_mutes_the_channel(window, x32):
    x32.values["/dca/1/on"] = 0
    refresh(window, x32)
    window.mic_panel.preacher.channel_buttons[1].click()
    assert x32.receive() == (PULPIT, "OFF")
    assert x32.is_silent()


def test_mic_button_is_visible_in_every_tab(app, window):
    window.show()
    for index in range(window.tabs.count()):
        window.tabs.setCurrentIndex(index)
        app.processEvents()
        assert window.mic_button.isVisible()


def test_state_does_not_change_while_button_is_pressed(window, x32):
    refresh(window, x32)
    window.mic_button.setDown(True)
    x32.values[PULPIT] = 0
    refresh(window, x32)
    assert window.mic_button.color == GREEN
    window.mic_button.click()
    assert x32.receive() == (PULPIT, "OFF")


# Abgleich mit dem Pult


def test_late_reply_does_not_undo_a_click(window, x32):
    refresh(window, x32)
    window.desk.request_all()
    x32.answer_queries()
    window.mic_button.click()
    assert x32.receive() == (PULPIT, "OFF")
    time.sleep(0.02)
    window.desk.read_replies()
    assert window.mic_button.text() == "Pult-Mikro STUMM ?"

    time.sleep(desk_module.SETTLE_TIME_S)
    x32.values[PULPIT] = 0
    refresh(window, x32)
    assert window.mic_button.text() == "Pult-Mikro STUMM"


def test_lost_command_shows_real_state_again(window, x32):
    refresh(window, x32)
    window.mic_button.click()
    x32.receive()
    time.sleep(desk_module.SETTLE_TIME_S)
    refresh(window, x32)
    assert window.mic_button.text() == "Pult-Mikro AN"


def test_missing_replies_are_marked(window, x32, monkeypatch):
    refresh(window, x32)
    monkeypatch.setattr(desk_module, "REPLY_TIMEOUT_S", 0)
    time.sleep(0.01)
    window.desk.read_replies()
    assert window.mic_button.text() == "Pult-Mikro AN ?"
    assert window.mic_panel.status.text()
    assert window.cue_panel.status.text()
    assert not window.mic_panel.preacher.fader.slider.isEnabled()


def test_failed_send_keeps_state_and_shows_error(window, x32, monkeypatch):
    refresh(window, x32)
    monkeypatch.setattr(OscMixer, "_transmit", fail)
    window.mic_button.click()
    window.cue_panel.buttons[5].click()
    window.mic_panel.preacher.fader.slider.setValue(100)
    assert window.mic_button.text() == "Pult-Mikro AN"
    assert window.cue_panel.marked == 0
    assert window.mic_panel.preacher.fader.slider.value() == round(0.75 * 1023)
    assert "Netzwerk nicht erreichbar" in window.statusBar().currentMessage()


def test_queries_survive_missing_network(window, monkeypatch):
    monkeypatch.setattr(OscMixer, "_transmit", fail)
    window.desk.request_all()
    window.desk.read_replies()
    assert window.statusBar().currentMessage() == ""


def test_foreign_and_broken_packets_are_ignored(window, x32):
    window.desk.request_all()
    x32.receive_raw()
    off = b"/dca/1/on\0\0\0,i\0\0\0\0\0\0"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
        other.sendto(off, ("127.0.0.1", x32.client[1]))
    for data in (
        b"",
        b"xyz",
        b"/dca/1/on\0\0\0,i\0\0\0",
        b"/dca/1/on\0\0\0,i\0\0\0\0\0\7",
        b"/dca/1/fader\0\0\0\0,f\0\0\x7f\xc0\0\0",
        b"/dca/7/on\0\0\0,i\0\0\0\0\0\1",
    ):
        x32.reply(data)
    time.sleep(0.02)
    window.desk.read_replies()
    assert window.desk.value("/dca/1/on") is None
    assert window.desk.value("/dca/1/fader") is None
    assert window.desk.value("/dca/7/on") is None


# Fader


@pytest.mark.parametrize(
    ("level", "text"),
    [
        (0, "-∞ dB"),
        (0.0625, "-60.0 dB"),
        (0.25, "-30.0 dB"),
        (0.5, "-10.0 dB"),
        (0.75, "0.0 dB"),
        (1, "10.0 dB"),
    ],
)
def test_level_to_text(level, text):
    assert level_to_text(level) == text


def test_fader_is_locked_until_position_is_known(window, x32):
    fader = window.mic_panel.vocals.fader
    assert not fader.slider.isEnabled()
    refresh(window, x32)
    assert fader.slider.isEnabled()
    assert (fader.slider.value(), fader.label.text()) == (512, "-10.0 dB")
    assert x32.is_silent()


@pytest.mark.parametrize(("column", "address"), [("preacher", 1), ("vocals", 2)])
def test_fader_controls_its_group(window, x32, column, address):
    refresh(window, x32)
    getattr(window.mic_panel, column).fader.slider.setValue(1023)
    assert x32.receive() == (f"/dca/{address}/fader", 1.0)
    assert x32.is_silent()


def test_dragging_is_throttled_but_last_position_is_sent(app, window, x32):
    refresh(window, x32)
    slider = window.mic_panel.preacher.fader.slider
    slider.setSliderDown(True)
    for position in range(700, 600, -1):
        slider.setValue(position)
    run_app(app, 0.2)
    slider.setSliderDown(False)
    assert x32.receive() == ("/dca/1/fader", pytest.approx(700 / 1023))
    assert x32.receive() == ("/dca/1/fader", pytest.approx(601 / 1023))
    assert x32.is_silent()


def test_polling_does_not_move_fader_while_dragging(window, x32):
    refresh(window, x32)
    slider = window.mic_panel.preacher.fader.slider
    slider.setSliderDown(True)
    slider.setValue(300)
    x32.receive()
    time.sleep(desk_module.SETTLE_TIME_S)
    refresh(window, x32)
    assert slider.value() == 300
    assert slider.isEnabled()


def test_mouse_wheel_does_not_move_fader(window, x32):
    refresh(window, x32)
    slider = window.mic_panel.preacher.fader.slider
    before = slider.value()
    event = QWheelEvent(
        QPointF(5, 5),
        QPointF(5, 5),
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(slider, event)
    assert slider.value() == before
    assert x32.is_silent()


# Cues


def framed(window):
    return [cue for cue, b in window.cue_panel.buttons.items() if "solid" in b.styleSheet()]


def test_cue_buttons_send_their_number_once(window, x32):
    for cue, name in CUES.items():
        button = window.cue_panel.buttons[cue]
        assert button.text() == name
        button.click()
        assert x32.receive() == ("/-action/gocue", cue)
        assert framed(window) == [cue]
    assert x32.is_silent()


def test_frame_follows_the_mixer(window, x32):
    assert framed(window) == []
    x32.values[SHOW_POSITION] = 5
    refresh(window, x32)
    assert framed(window) == [5]
    assert window.cue_panel.status.text() == ""


def test_no_frame_for_cue_without_button(window, x32):
    x32.values[SHOW_POSITION] = 9
    refresh(window, x32)
    assert framed(window) == []
    assert "anderer Cue" in window.cue_panel.status.text()


def test_no_frame_when_mixer_shows_scenes(window, x32):
    x32.values[SHOW_POSITION] = 3
    x32.values[SHOW_CONTROL] = 1
    refresh(window, x32)
    assert framed(window) == []
    assert "Cue-Liste" in window.cue_panel.status.text()


# Uhr


@pytest.mark.parametrize("size", [(200, 200), (480, 425), (300, 700), (1600, 500)])
def test_clock_hands_point_to_the_time(app, monkeypatch, size):
    class ThreeOClock(QTime):
        @staticmethod
        def currentTime():
            return QTime(3, 0, 30)

    monkeypatch.setattr(clock_module, "QTime", ThreeOClock)
    clock = clock_module.AnalogClock()
    clock.resize(*size)
    image = clock.grab().toImage()
    center = clock.rect().center()
    unit = min(size) / 200

    def lightness(x, y):
        return image.pixelColor(center + QPoint(round(x * unit), round(y * unit))).lightness()

    assert lightness(30, 0) > 200  # Stundenzeiger auf der 3
    assert lightness(2.6, -50) > 200  # Minutenzeiger eine halbe Minute nach der 12
    assert lightness(-30, 0) < 60  # Richtung 9 ist frei
    assert lightness(0, 50) < 60  # kein Sekundenzeiger auf der 6


# Einstellungen und Simulation


def test_new_ip_is_saved_and_forgets_old_state(window, settings, x32):
    settings._store.setValue("mixerPort", x32.port)
    refresh(window, x32)
    window.change_mixer_ip("127.0.0.2")
    assert settings.mixer_ip == "127.0.0.2"
    assert window.mic_button.color == GRAY
    assert framed(window) == []
    assert x32.is_silent()


def test_invalid_ip_is_rejected(window, settings, monkeypatch):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))
    window.change_mixer_ip("192.0.2")
    assert warnings
    assert settings.mixer_ip == ""


@pytest.mark.parametrize(
    ("text", "valid"),
    [
        ("192.0.2.1", True),
        ("0.0.0.0", False),
        ("192.0.2", False),
        ("256.1.1.1", False),
        ("", False),
    ],
)
def test_ip_validation(text, valid):
    assert is_valid_ip(text) is valid


def test_window_geometry_is_restored(settings, window):
    window.resize(QSize(640, 700))
    window.move(QPoint(30, 40))
    window.close()
    assert settings.window_size == QSize(640, 700)
    assert settings.window_position == QPoint(30, 40)


def test_simulation_answers_itself_and_sends_nothing(app, settings):
    with SimulatedX32() as x32:
        mixer = SimulatedMixer()
        window = MainWindow(settings, mixer)
        window.change_mixer_ip(x32.ip)
        window.desk.start()
        run_app(app, 0.2)
        assert window.mic_button.text() == "Pult-Mikro AN"
        window.mic_button.click()
        window.cue_panel.buttons[5].click()
        window.mic_panel.vocals.fader.slider.setValue(0)
        assert mixer.sent == [(PULPIT, "OFF"), ("/-action/gocue", 5), ("/dca/2/fader", 0.0)]
        run_app(app, 1.5)
        window.desk.stop()
        assert window.mic_button.text() == "Pult-Mikro STUMM"
        assert framed(window) == [5]
        assert window.mic_panel.vocals.fader.label.text() == "-∞ dB"
        assert "SIMULATION" in window.windowTitle()
        assert x32.is_silent()


def test_icon_exists():
    assert ICON.is_file()


def test_without_ip_nothing_is_sent(app, settings, monkeypatch):
    assert settings.mixer_ip == ""
    mixer = OscMixer(settings.mixer_ip, settings.mixer_port)
    sent = []
    monkeypatch.setattr(mixer, "_socket", type("Socket", (), {"sendto": sent.append}))
    window = MainWindow(settings, mixer)
    window.desk.request_all()
    window.mic_button.click()
    assert sent == []
    assert "keine IP-Adresse" in window.statusBar().currentMessage()


def test_first_start_asks_for_ip_once(app, settings, monkeypatch):
    questions = []

    def answer(*_):
        questions.append(1)
        return "127.0.0.2", True

    monkeypatch.setattr(QInputDialog, "getText", answer)
    window = MainWindow(settings, SimulatedMixer())
    window.ask_for_missing_ip()
    window.ask_for_missing_ip()
    assert settings.mixer_ip == "127.0.0.2"
    assert len(questions) == 1


def test_help_menu(window):
    titles = [action.text() for action in window.menuBar().actions()[2].menu().actions()]
    assert [title for title in titles if title] == [
        "&Bedienung...",
        "&Keine Verbindung?",
        "Nach &Updates suchen...",
        "&Über PultApp...",
    ]


@pytest.mark.parametrize("file", ["bedienung.html", "verbindung.html"])
def test_help_is_shown(window, file):
    window.show_help("Hilfe", file)
    dialog = window.findChild(QDialog)
    assert dialog.isVisible() and not dialog.isModal()
    assert "Pult" in dialog.findChild(QTextBrowser).toPlainText()


# Wechsel zwischen Pult und Simulation


def drain(x32):
    while not x32.is_silent():
        pass


def use_port(settings, x32):
    settings.mixer_ip = x32.ip
    settings._store.setValue("mixerPort", x32.port)


def answer_question(monkeypatch, answer):
    button = getattr(QMessageBox.StandardButton, answer)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: button)


def test_simulation_stops_everything_to_the_mixer(app, window, settings, x32):
    click_orange(window, x32)  # ein Befehl für die Gruppe steht noch aus
    window.mic_panel.vocals.fader.slider.setValue(400)
    window.mic_panel.vocals.fader.slider.setValue(300)  # wird erst nach 50 ms gesendet
    window.desk.start()
    window.mode_action.trigger()
    drain(x32)  # was vor dem Wechsel abgeschickt wurde

    window.mic_button.click()
    window.desk.go_cue(3)
    run_app(app, 2.5)
    window.desk.stop()
    assert x32.is_silent()
    assert window.windowTitle() == "PultApp (SIMULATION)"
    assert settings.simulation


@pytest.mark.parametrize("answer", ["Yes", "No"])
def test_connecting_asks_first(settings, x32, monkeypatch, answer):
    use_port(settings, x32)
    window = MainWindow(settings, SimulatedMixer())
    answer_question(monkeypatch, answer)
    window.mode_action.trigger()
    assert x32.is_silent()  # das Verbinden selbst sendet nichts
    window.desk.set_on(PULPIT, False)
    if answer == "Yes":
        assert x32.receive() == (PULPIT, "OFF")
        assert window.windowTitle() == "PultApp"
    else:
        assert x32.is_silent()
        assert window.desk.simulated


def test_connecting_without_ip_stays_in_simulation(settings, monkeypatch):
    window = MainWindow(settings, SimulatedMixer())
    answer_question(monkeypatch, "Yes")
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("", False))
    window.mode_action.trigger()
    assert window.desk.simulated


def test_simulated_fader_move_never_reaches_the_mixer(app, settings, x32):
    use_port(settings, x32)
    window = MainWindow(settings, SimulatedMixer())
    window.desk.request_all()
    window.desk.read_replies()
    slider = window.mic_panel.preacher.fader.slider
    slider.setValue(400)
    slider.setValue(300)  # noch nicht gesendet
    window.set_simulation(False)
    run_app(app, 0.2)
    assert x32.is_silent()


@pytest.mark.parametrize(
    ("arguments", "saved", "simulated"),
    [(["--simulation"], False, True), ([], True, True), ([], False, False)],
)
def test_mode_at_start(app, settings, x32, monkeypatch, arguments, saved, simulated):
    use_port(settings, x32)
    settings.simulation = saved
    windows = []

    class RecordedWindow(MainWindow):
        def __init__(self, *args):
            super().__init__(*args)
            windows.append(self)

    monkeypatch.setattr(main_module, "AppSettings", lambda: settings)
    monkeypatch.setattr(main_module, "MainWindow", RecordedWindow)
    monkeypatch.setattr(main_module, "QApplication", lambda _: app)
    monkeypatch.setattr(app, "exec", lambda: 0, raising=False)
    monkeypatch.setattr(sys, "argv", ["pultapp", *arguments])
    main_module.main()
    windows[0].desk.stop()
    assert windows[0].desk.simulated is simulated
    assert x32.is_silent() is simulated
    assert settings.simulation is saved


# Bedienung der Fader mit der Maus


@pytest.fixture
def fader(app, window, x32):
    window.tabs.setCurrentIndex(1)
    window.show()
    refresh(window, x32)
    window.desk.read_replies()
    return window.mic_panel.vocals.fader.slider


def test_single_click_does_not_move_fader(fader, x32):
    for y in (5, fader.height() // 2, fader.height() - 5):
        QTest.mouseClick(fader, Qt.MouseButton.LeftButton, pos=QPoint(40, y))
        QTest.qWait(QApplication.doubleClickInterval() + 20)
    assert fader.value() == 512
    assert x32.is_silent()


def test_double_click_sets_fader_to_zero_db(fader, x32):
    position = QPoint(40, fader.height() - 5)
    QTest.mouseClick(fader, Qt.MouseButton.LeftButton, pos=position)
    assert x32.is_silent()
    QTest.mouseDClick(fader, Qt.MouseButton.LeftButton, pos=position)
    assert x32.receive() == ("/dca/2/fader", pytest.approx(0.75, abs=0.001))
    assert fader.parent().label.text() == "0.0 dB"
    assert not fader.isSliderDown()


def test_locked_fader_ignores_mouse(app, window, x32):
    window.tabs.setCurrentIndex(1)
    window.show()
    slider = window.mic_panel.vocals.fader.slider
    QTest.mouseDClick(slider, Qt.MouseButton.LeftButton, pos=QPoint(40, 50))
    assert slider.value() == 0
    assert x32.is_silent()


def test_fader_follows_the_mouse(fader):
    start = QPoint(40, 100)
    QTest.mousePress(fader, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(fader, start + QPoint(0, 10))
    assert fader.value() == 512
    QTest.mouseMove(fader, start + QPoint(0, 30))
    moved = fader.position_y(fader.value() / 1023) - fader.position_y(512 / 1023)
    assert moved == pytest.approx(20, abs=0.5)
    QTest.mouseRelease(fader, Qt.MouseButton.LeftButton, pos=start + QPoint(0, 30))
    assert not fader.isSliderDown()


@pytest.mark.parametrize("db", FaderSlider.SCALE)
def test_fader_scale_matches_the_display(db):
    assert level_to_text(db_to_level(db)) == f"{db:.1f} dB"


@pytest.mark.parametrize("value", [0, 300, 767, 1023])
def test_white_line_marks_the_position(fader, value):
    fader.setValue(value)
    image = fader.grab().toImage()
    x = FaderSlider.SCALE_WIDTH + (fader.width() - FaderSlider.SCALE_WIDTH) // 2 + 12
    white = [y for y in range(image.height()) if image.pixelColor(x, y).lightness() > 250]
    assert sum(white) / len(white) + 0.5 == pytest.approx(fader.position_y(value / 1023), abs=1)
