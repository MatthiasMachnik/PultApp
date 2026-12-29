import pytest
from PySide6.QtWidgets import QMessageBox

from pultapp.config import ConfigDialog
from pultapp.controls import addresses
from pultapp.main_window import MainWindow
from pultapp.mixer import OscMixer
from pultapp.show import MONITORS, Layout, Monitor


@pytest.fixture
def window(settings, x32):
    settings.mixer_ip = x32.ip
    window = MainWindow(settings, OscMixer(x32.ip, x32.port))
    yield window
    window.desk.stop()


def titles(window):
    return [window.tabs.tabText(i) for i in range(window.tabs.count())]


def save(window, dialog):
    dialog.accept()
    assert dialog.result() == dialog.DialogCode.Accepted
    window.apply_config(dialog)


def test_defaults_are_shown_and_saving_them_changes_nothing(window, settings, x32):
    dialog = ConfigDialog(settings)
    assert dialog.ip == x32.ip
    assert [c.number for c in dialog.mics[1]] == [1, 2, 3, 0, 0, 0]
    assert [c.number for c in dialog.mics[2]] == [4, 5, 6, 0, 0, 0]
    assert dialog.layout_choice == Layout()
    panel = window.mic_panel
    save(window, dialog)
    assert window.mic_panel is panel
    assert x32.is_silent()


def test_other_mics_appear_and_control_their_channel(window, settings, x32):
    dialog = ConfigDialog(settings)
    dialog.mics[2][1].number = 0
    dialog.mics[2][5].number = 25
    window.tabs.setCurrentIndex(1)
    save(window, dialog)
    assert x32.is_silent()
    assert window.tabs.currentWidget() is window.mic_panel
    buttons = window.mic_panel.vocals.channel_buttons
    assert list(buttons) == [4, 6, 25]
    buttons[25].click()
    assert x32.receive() == ("/ch/25/mix/on", "OFF")

    again = MainWindow(settings, OscMixer(x32.ip, x32.port))
    assert list(again.mic_panel.vocals.channel_buttons) == [4, 6, 25]
    queried = addresses(settings.layout)
    assert "/ch/25/mix/on" in queried
    assert "/ch/05/mix/on" not in queried


def test_hidden_mics_are_still_muted_before_the_group_opens(window, settings, x32):
    dialog = ConfigDialog(settings)
    dialog.mics[1][1].number = 0  # Prediger ausgeblendet
    dialog.mics[1][3].number = 25
    save(window, dialog)
    assert "/ch/02/mix/on" in addresses(settings.layout)
    window.desk._values |= {"/ch/01/mix/on": 1, "/dca/1/on": 0}
    window.desk.updated.emit()
    window.mic_button.click()
    muted = [x32.receive() for _ in range(3)]
    assert muted == [(f"/ch/{n:02}/mix/on", "OFF") for n in (2, 3, 25)]
    assert x32.is_silent()


def test_other_bus_for_a_monitor(window, settings, x32):
    dialog = ConfigDialog(settings)
    row = dialog.monitors[2]
    row.bus.number = 14
    assert row.name.text() == "Bus 14"
    row.name.setText("Monitor Chor")
    window.tabs.setCurrentIndex(5)
    save(window, dialog)
    assert titles(window)[3:] == ["Monitor Pult", "Monitor Keyb", "Monitor Chor"]
    panel = window.monitor_panels[2]
    assert window.tabs.currentWidget() is panel
    assert panel.channels == [0] * 16
    window.desk.set_on(panel.monitor.switch, False)
    assert x32.receive() == ("/bus/14/mix/on", "OFF")
    window.desk.request_all()
    queries = [x32.receive_raw().rstrip(b"\0").decode() for _ in range(15)]
    assert queries[-2:] == ["/bus/14/mix/on", "/bus/14/mix/fader"]


def test_own_name_survives_a_bus_change(settings):
    row = ConfigDialog(settings).monitors[0]
    row.name.setText("Klavier")
    row.bus.number = 14
    assert row.monitor == Monitor("Klavier", 14)


def test_pulpit_monitor_moves_to_the_front_once(settings):
    assert settings.layout.monitors == MONITORS
    old = (Monitor("Klavier", 11), Monitor("Monitor Pult", 12), Monitor("Monitor Key2", 13))
    settings.layout = Layout(monitors=old)
    assert settings.layout.monitors == old  # selbst so gewählt
    settings._store.remove("monitor order")  # von 2.10 gespeichert
    assert settings.layout.monitors == (old[1], old[0], old[2])


def test_everything_can_be_chosen_only_once(settings):
    dialog = ConfigDialog(settings)
    assert not dialog.mics[2][5].model().item(1).isEnabled()  # Pult liegt bei Prediger
    assert not dialog.monitors[0].bus.model().item(10).isEnabled()  # Bus 11
    dialog.mics[1][0].number = 0
    assert dialog.mics[2][5].model().item(1).isEnabled()


def test_reset_keeps_the_ip(window, settings, x32):
    settings.layout = Layout(monitors=(Monitor("A", 1), Monitor("B", 2), Monitor("C", 3)))
    window.apply_layout()
    assert titles(window)[3:] == ["A", "B", "C"]
    dialog = ConfigDialog(settings)
    dialog.default_button.click()
    save(window, dialog)
    assert titles(window)[3:] == [m.name for m in MONITORS]
    assert settings.mixer_ip == x32.ip


def test_invalid_ip_keeps_the_page_open(settings, monkeypatch):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))
    dialog = ConfigDialog(settings)
    dialog.ip_edit.setText("300.1.1.1")
    dialog.accept()
    assert warnings
    assert dialog.result() == 0


def test_page_works_without_ip(settings):
    dialog = ConfigDialog(settings)
    assert dialog.ip == ""
    dialog.accept()
    assert dialog.result() == dialog.DialogCode.Accepted


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("mics dca 1", "4-0-0-0-0-0"),  # liegt schon bei Vocals
        ("mics dca 1", "1-x"),
        ("monitor tab 1 bus", 12),
        ("monitor tab 1 bus", 17),
        ("monitor tab 1 bus", "x"),
    ],
)
def test_invalid_settings_fall_back_to_the_defaults(settings, key, value):
    settings._store.setValue(key, value)
    assert settings.layout == Layout()
