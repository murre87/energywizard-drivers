"""FTW-lärdomen 4 (2026-12-21): okänt är inte senaste värdet och en
delsumma är ingen total. Svarar en av flera växelriktare/batteribankar
inte är totalen okänd (None) - aldrig summan av resten, aldrig 0."""
import pytest

from drivers import host
from drivers.battery_generic import GenericBatteryDriver
from drivers.solar_generic import GenericNumberSolarDriver


class FakeHA:
    def __init__(self, states):
        self.states = states
        self._states_cache = {}

    def _get_numeric_state(self, e):
        return self.states.get(e)

    def get_power_w(self, e):
        return self.states.get(e)

    def _get_raw_state(self, e):
        return None


@pytest.fixture
def fake():
    def make(states):
        host.bind(homeassistant=FakeHA(states))
    yield make
    host.unbind()


def test_sol_summa_okand_om_en_vaxelriktare_tyst(fake):
    fake({"sensor.vr1": 3000.0, "sensor.vr2": None})
    d = GenericNumberSolarDriver(
        {"pv_power_w": ["sensor.vr1", "sensor.vr2"], "sum_inverters": True})
    assert d.read_production()["pv_power_w"] is None


def test_batteribankar_okanda_om_en_tyst(fake):
    fake({"sensor.soc1": 80.0, "sensor.soc2": None,
          "sensor.p1": 1000.0, "sensor.p2": None})
    d = GenericBatteryDriver(entities={
        "soc": ["sensor.soc1", "sensor.soc2"], "bank_kwh": [10, 10],
        "power": ["sensor.p1", "sensor.p2"]})
    st = d.read_state()
    assert st["soc_pct"] is None and st["power_w"] is None


def test_allt_svarar_summeras(fake):
    fake({"sensor.vr1": 3000.0, "sensor.vr2": 1500.0,
          "sensor.soc1": 80.0, "sensor.soc2": 40.0,
          "sensor.p1": 1000.0, "sensor.p2": 500.0})
    sol = GenericNumberSolarDriver(
        {"pv_power_w": ["sensor.vr1", "sensor.vr2"], "sum_inverters": True})
    assert sol.read_production()["pv_power_w"] == 4500.0
    bat = GenericBatteryDriver(entities={
        "soc": ["sensor.soc1", "sensor.soc2"], "bank_kwh": [10, 30],
        "power": ["sensor.p1", "sensor.p2"]})
    st = bat.read_state()
    assert st["soc_pct"] == 50.0 and st["power_w"] == 1500.0
