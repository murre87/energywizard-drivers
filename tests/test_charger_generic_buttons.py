"""Laddbox med start-/stoppknappar (Sungrow AC007/AC011E/AC22E via TCzerny/ha-modbus-manager) mot en falsk värd.

Ordningen följer evcc:s charger/sungrow.go: på = tillgänglig (switch) + start; av = stopp, laddboxen förblir tillgänglig."""
import pytest

from drivers import host
from drivers import charger_generic
from drivers.charger_generic import GenericChargerDriver, normalize_status

ENT = {"status": "sensor.wb_charging_status", "current_limit": "number.wb_output_current",
       "start_button": "button.wb_start_charging", "stop_button": "button.wb_stop_charging",
       "switch": "switch.wb_charger_enable"}


class FakeHA:
    def __init__(self):
        self.calls = []
    def press_button(self, e):
        self.calls.append(("press", e)); return True
    def set_switch(self, e, on):
        self.calls.append(("switch", e, on)); return True
    def set_number(self, e, v):
        self.calls.append(("number", e, v)); return True


@pytest.fixture
def ha():
    f = FakeHA()
    host.bind(homeassistant=f)
    yield f
    host.unbind()


def test_pa_och_av(ha):
    d = GenericChargerDriver("ev", ENT)
    d.turn_on()
    assert d.set_limit_a(10)
    d.turn_off()
    assert ha.calls == [("switch", "switch.wb_charger_enable", True), ("press", "button.wb_start_charging"),
                        ("number", "number.wb_output_current", 10), ("press", "button.wb_stop_charging")]


def test_noll_ampere_varje_varv_trycker_stopp_en_gang(ha, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(charger_generic.time, "time", lambda: now[0])
    d = GenericChargerDriver("ev", ENT)
    for _ in range(5):
        d.set_limit_a(0); now[0] += 30
    assert ha.calls == [("press", "button.wb_stop_charging")]
    now[0] += charger_generic.BUTTON_REPEAT_S
    d.set_limit_a(0)
    assert len(ha.calls) == 2


def test_utan_knappar_som_forut(ha):
    d = GenericChargerDriver("ev", {"switch": "switch.x"})
    d.turn_on(); d.turn_off()
    assert ha.calls == [("switch", "switch.x", True), ("switch", "switch.x", False)]


@pytest.mark.parametrize("raw, expected", [
    ("Idle", "disconnected"), ("Standby", "awaiting_start"), ("Charging", "charging"),
    ("Charging suspended (pile)", "paused"), ("Charging suspended (vehicle)", "completed"),
    ("Charging completed", "completed"), ("Disabled", "offline"), ("Fault", "offline"),
])
def test_sungrow_status(raw, expected):
    assert normalize_status(raw) == expected


def test_has_current_limit():
    """EW-Z9HDB: systemtestet ska kunna namnge saknad strömgräns-entitet."""
    assert GenericChargerDriver("ev", {"switch": "switch.x"}).has_current_limit is False
    assert GenericChargerDriver("ev", ENT).has_current_limit is True
    d = GenericChargerDriver("ev", {"switch": "switch.x"},
                             current_limit_service={"service": "zaptec.set_current", "field": "max_current"})
    assert d.has_current_limit is True
