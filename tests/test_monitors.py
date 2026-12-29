import struct
import time

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QScrollArea

from pultapp import desk as desk_module
from pultapp.controls import GREEN, ORANGE, RED
from pultapp.main_window import MainWindow
from pultapp.mixer import OscMixer
from pultapp.show import MONITORS, TAP_SUBGROUP

PULT, KEYB, KEY2 = range(3)
POST = 4


@pytest.fixture
def window(settings, x32):
    for bus, muted in ((11, 1), (12, 1), (13, 0)):
        x32.values |= {f"/bus/{bus}/mix/on": muted, f"/bus/{bus}/mix/fader": 0.5}
        for channel in range(1, 33):
            path = f"/ch/{channel:02}/mix"
            x32.values |= {f"{path}/{bus}/level": 0.75, f"{path}/{bus}/on": 1}
            x32.values[f"{path}/{(bus - 1) | 1}/type"] = POST
    x32.values["/dca/7/on"] = 1
    window = MainWindow(settings, OscMixer(x32.ip, x32.port))
    yield window
    window.desk.stop()


def answer(x32):
    """Beantwortet alle Abfragen. Liefert deren Adressen und die Befehle dazwischen."""
    queries, commands = [], []
    x32._socket.settimeout(0.05)
    while True:
        try:
            data, x32.client = x32._socket.recvfrom(1024)
        except TimeoutError:
            return queries, commands
        address = data.split(b"\0")[0].decode()
        if b"," in data:
            commands.append(address)
            continue
        queries.append(address)
        value = x32.values[address]
        kind, layout = (b",f\0\0", ">f") if isinstance(value, float) else (b",i\0\0", ">i")
        x32.reply(data + kind + struct.pack(layout, value))


def open_monitor(window, x32, index):
    window.tabs.setCurrentIndex(3 + index)
    return refresh(window, x32)


def refresh(window, x32):
    window.desk.request_all()
    queries, commands = answer(x32)
    assert commands == []
    time.sleep(0.02)
    window.desk.read_replies()
    return queries


def choose(strip, channel):
    strip.chooser.setCurrentIndex(channel)


def test_default_channels(window):
    assert [
        [strip.chooser.currentText() for strip in panel.strips if strip.channel]
        for panel in window.monitor_panels
    ] == [
        ["Pult", "Prediger", "Übersetzer", "Gesangleiter", "Grün", "Rot", "Keys L", "Keys R"],
        ["Pult", "Prediger", "Übersetzer", "Gesangleiter"],
        ["Pult", "Prediger", "Übersetzer", "Gesangleiter", "Keys L", "Keys R"],
    ]
    assert all(len(panel.strips) == 16 for panel in window.monitor_panels)


def test_only_the_visible_monitor_is_queried(window, x32):
    def monitor_queries(queries):
        return {a for a in queries if "/mix/1" in a or a.startswith("/bus") or a == "/dca/7/on"}

    window.tabs.setCurrentIndex(1)
    assert monitor_queries(refresh(window, x32)) == set()
    first = monitor_queries(open_monitor(window, x32, PULT))
    assert first == set(window.monitor_panels[PULT].addresses())
    assert len(first) == 3 + 8 * 3
    # Der Abgriff wird je Öffnen nur einmal gebraucht.
    assert len(monitor_queries(refresh(window, x32))) == 3 + 8 * 2
    window.tabs.setCurrentIndex(0)
    assert monitor_queries(refresh(window, x32)) == set()


def test_full_monitor_stays_within_limits(window, x32):
    panel = window.monitor_panels[KEYB]
    for number, strip in enumerate(panel.strips, 1):
        choose(strip, number)
    open_monitor(window, x32, KEYB)
    assert len(refresh(window, x32)) == 13 + 2 + 16 * 2
    assert all(strip.fader.slider.isEnabled() for strip in panel.strips)


def test_opening_a_monitor_asks_at_once_when_running(window, x32):
    window.desk.start()
    answer(x32)
    window.tabs.setCurrentIndex(3 + KEYB)
    queries, commands = answer(x32)
    assert set(window.monitor_panels[KEYB].addresses()) <= set(queries)
    assert commands == []


@pytest.mark.parametrize("index", [KEYB, PULT, KEY2])
def test_each_fader_controls_its_own_send(window, x32, index):
    open_monitor(window, x32, index)
    panel = window.monitor_panels[index]
    bus = MONITORS[index].bus
    for strip in panel.strips:
        if strip.channel:
            strip.fader.slider.setValue(0)
            assert x32.receive() == (f"/ch/{strip.channel:02}/mix/{bus}/level", 0.0)
            strip.button.click()
            assert x32.receive() == (f"/ch/{strip.channel:02}/mix/{bus}/on", "OFF")
        else:
            assert not strip.fader.slider.isEnabled()
            assert strip.button is None
    panel.fader.slider.setValue(1023)
    assert x32.receive() == (f"/bus/{bus}/mix/fader", 1.0)
    was_on = panel.mute_button.color == GREEN
    panel.mute_button.click()
    assert x32.receive() == (f"/bus/{bus}/mix/on", "OFF" if was_on else "ON")
    assert x32.is_silent()


def test_fader_is_locked_until_the_level_is_known(window, x32):
    window.tabs.setCurrentIndex(3 + KEYB)
    strip = window.monitor_panels[KEYB].strips[0]
    assert not strip.fader.slider.isEnabled()
    assert strip.fader.label.text() == "?"
    refresh(window, x32)
    assert strip.fader.slider.isEnabled()
    assert strip.fader.label.text() == "0.0 dB"


def test_choosing_a_channel_sends_no_command_and_is_saved(window, settings, x32):
    open_monitor(window, x32, KEYB)
    panel = window.monitor_panels[KEYB]
    x32.values["/ch/11/mix/11/level"] = 0.5
    choose(panel.strips[4], 11)
    choose(panel.strips[0], 0)
    assert not panel.strips[3].fader.slider.isEnabled()
    refresh(window, x32)
    assert panel.strips[3].fader.label.text() == "-10.0 dB"
    assert panel.strips[3].fader.slider.isEnabled()
    assert panel.strips[4].fader.label.text() == ""

    again = MainWindow(settings, OscMixer(x32.ip, x32.port))
    assert again.monitor_panels[KEYB].channels == [2, 3, 4, 11] + [0] * 12
    assert again.monitor_panels[KEY2].channels[:6] == [1, 2, 3, 4, 15, 16]


def test_unsent_position_does_not_reach_the_new_channel(app, window, x32):
    open_monitor(window, x32, KEYB)
    strip = window.monitor_panels[KEYB].strips[0]
    strip.fader.slider.setValue(700)
    strip.fader.slider.setValue(300)  # wird erst nach 50 ms gesendet
    choose(strip, 9)
    deadline = time.monotonic() + 0.2
    while time.monotonic() < deadline:
        app.processEvents()
    assert answer(x32)[1] == ["/ch/01/mix/11/level"]


def test_a_channel_can_be_chosen_only_once(window):
    panel = window.monitor_panels[KEYB]
    model = panel.strips[4].chooser.model()
    assert not model.item(1).isEnabled()
    choose(panel.strips[0], 0)
    assert model.item(1).isEnabled()


@pytest.mark.parametrize(
    "saved", ["", "x", "1-2", "-".join(["1", "1"] + ["0"] * 14), "-".join(["33"] + ["0"] * 15)]
)
def test_invalid_selection_falls_back_to_default(settings, saved):
    settings._store.setValue("monitor bus 11", saved)
    assert settings.monitor_channels(MONITORS[KEYB]) == [1, 2, 3, 4] + [0] * 12


def test_subgroup_send_has_no_level(window, x32):
    x32.values["/ch/05/mix/13/type"] = TAP_SUBGROUP
    panel = window.monitor_panels[KEY2]
    choose(panel.strips[6], 5)
    open_monitor(window, x32, KEY2)
    fader = panel.strips[6].fader
    assert (fader.slider.isEnabled(), fader.label.text()) == (False, "fest")
    assert "Subgruppe" in panel.status.text()
    choose(panel.strips[6], 0)
    assert "Subgruppe" not in panel.status.text()
    choose(panel.strips[6], 7)
    refresh(window, x32)
    assert fader.slider.isEnabled()


def test_mute_button_shows_the_dca(window, x32):
    x32.values["/dca/7/on"] = 0
    open_monitor(window, x32, PULT)
    panel = window.monitor_panels[PULT]
    assert (panel.mute_button.color, panel.mute_button.text()) == (ORANGE, "DCA stumm")
    assert "DCA 7" in panel.status.text()
    open_monitor(window, x32, KEY2)
    assert window.monitor_panels[KEY2].mute_button.color == RED


def test_missing_replies_lock_the_faders(window, x32, monkeypatch):
    open_monitor(window, x32, KEYB)
    panel = window.monitor_panels[KEYB]
    assert panel.status.text() == ""
    monkeypatch.setattr(desk_module, "REPLY_TIMEOUT_S", 0)
    time.sleep(0.01)
    window.desk.read_replies()
    assert panel.status.text()
    assert not panel.fader.slider.isEnabled()
    assert not panel.strips[0].fader.slider.isEnabled()


def test_mouse_wheel_does_not_change_the_channel(window):
    chooser = window.monitor_panels[KEYB].strips[0].chooser
    event = QWheelEvent(
        QPointF(5, 5),
        QPointF(5, 5),
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(chooser, event)
    assert chooser.currentData() == 1


def test_sum_stays_visible_on_the_left_while_channels_scroll(app, window):
    window.resize(500, 700)
    window.tabs.setCurrentIndex(3 + KEYB)
    panel = window.monitor_panels[KEYB]
    for number, strip in enumerate(panel.strips[4:], 5):
        choose(strip, number)  # 16 Kanäle sind überall breiter als das Fenster
    window.show()
    app.processEvents()

    def left(widget):
        return widget.mapTo(panel, QPoint(0, 0)).x()

    first, before = left(panel.strips[0]), left(panel.fader)
    bar = panel.findChild(QScrollArea).horizontalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(bar.maximum())
    app.processEvents()
    assert left(panel.fader) == before < first
    assert left(panel.strips[0]) < first


def shown(panel):
    return [s.chooser.currentText() for s in panel.strips if not s.isHidden()]


def test_only_chosen_channels_and_one_empty_place_are_shown(window, x32):
    open_monitor(window, x32, KEYB)
    panel = window.monitor_panels[KEYB]
    names = ["Pult", "Prediger", "Übersetzer", "Gesangleiter"]
    assert shown(panel) == [*names, "+ Kanal"]
    choose(panel.strips[4], 11)
    assert shown(panel) == [*names, "Bass", "+ Kanal"]
    choose(panel.strips[1], 0)
    assert shown(panel) == ["Pult", "Übersetzer", "Gesangleiter", "Bass", "+ Kanal"]
    # Der nachgerückte Kanal wird von seinem Fader und seinem Schalter gesteuert.
    refresh(window, x32)
    panel.strips[1].fader.slider.setValue(0)
    assert x32.receive() == ("/ch/03/mix/11/level", 0.0)
    panel.strips[1].button.click()
    assert x32.receive() == ("/ch/03/mix/11/on", "OFF")
    assert x32.is_silent()


def test_no_empty_place_when_all_are_used(window):
    panel = window.monitor_panels[KEYB]
    for number, strip in enumerate(panel.strips[4:], 5):
        choose(strip, number)
    assert len(shown(panel)) == 16
    assert "+ Kanal" not in shown(panel)
    for _ in range(16):
        choose(panel.strips[0], 0)
    assert shown(panel) == ["+ Kanal"]


def test_gaps_saved_by_an_older_version_are_closed(settings):
    settings._store.setValue("monitor bus 11", "-".join(["0", "7", "0", "9"] + ["0"] * 12))
    assert settings.monitor_channels(MONITORS[KEYB]) == [7, 9] + [0] * 14
