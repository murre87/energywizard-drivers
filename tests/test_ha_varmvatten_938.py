"""#938 (energywizard): varmvattenstyrning via ha_entities, NIBE F-serien.

Start/stopp per komfortläge (Normal 47044/47048, Economy 47045/47049, Luxury
47043/47047) skrivs med samma värden till alla mappade par; komfortläget (47041)
läses bara och periodisk höjning (47046) rörs aldrig. BT7 (topp) och BT6
(laddning) läses var för sig. Körs mot en falsk värd, utan motorn."""
import types

import pytest

from drivers import host

STATES = {
    "sensor.bt7": {"state": "52", "attributes": {}},
    "sensor.bt6": {"state": "48", "attributes": {}},
    "number.start_normal": {"state": "50", "attributes": {"min": 35, "max": 60, "step": 1}},
    "number.stop_normal": {"state": "55", "attributes": {"min": 40, "max": 65, "step": 1}},
    "number.start_economy": {"state": "45", "attributes": {}},
    "number.stop_economy": {"state": "50", "attributes": {}},
    "number.start_luxury": {"state": "55", "attributes": {}},
    "number.stop_luxury": {"state": "60", "attributes": {}},
    "select.komfort": {"state": "Economy", "attributes": {}},
}
WRITES = []
RECORDS = []


class FakeHA:
    _states_cache = STATES

    def _get_raw_state(self, e):
        state = (STATES.get(e) or {}).get("state")
        return None if state in (None, "", "unknown", "unavailable") else state

    def _get_numeric_state(self, e):
        try:
            return float(STATES[e]["state"])
        except (KeyError, ValueError):
            return None

    def set_number(self, e, v):
        WRITES.append((e, v))
        STATES[e]["state"] = str(v)
        return True

    def __getattr__(self, name):
        return lambda *a, **k: None


@pytest.fixture(autouse=True)
def fake_host():
    WRITES.clear()
    RECORDS.clear()
    host.bind(homeassistant=FakeHA(),
              shadow=types.SimpleNamespace(active=lambda: False,
                                           record=lambda *a: RECORDS.append(a)),
              pump_shadow=types.SimpleNamespace(allowed=lambda cfg: True),
              hot_water_observation=types.SimpleNamespace(temperature=lambda *a, **k: None))
    yield
    host.unbind()


ENTS = {"water_temp_top": "sensor.bt7", "water_temp_mid": "sensor.bt6",
        "water_start": "number.start_normal", "water_stop": "number.stop_normal",
        "water_start_economy": "number.start_economy", "water_stop_economy": "number.stop_economy",
        "water_start_luxury": "number.start_luxury", "water_stop_luxury": "number.stop_luxury",
        "water_comfort_mode": "select.komfort"}


def _drv(entities=None, cfg=None):
    from drivers.heatpump_ha_entities import HaEntitiesHeatPumpDriver
    return HaEntitiesHeatPumpDriver(entities or ENTS, cfg=cfg or {})


def test_bt6_bt7_och_komfortlage_lases():
    out = _drv().read_sensors()
    assert out["water_temp_top"] == 52.0 and out["water_temp_mid"] == 48.0
    assert out["water_temp"] == 52.0
    assert out["water_start_temp"] == 50.0 and out["water_setpoint"] == 55.0
    assert out["water_comfort_mode"] == "economy"


def test_samma_varden_till_alla_par_och_sankning_flyttar_start_forst():
    d = _drv()
    assert d.set_water_stop_temp(40.0)          # korsar gamla starten 50: start flyttas först
    assert WRITES[0] == ("number.start_normal", 35.0)
    assert d.set_water_start_temp(35.0)
    written = set(WRITES)
    for suffix in ("normal", "economy", "luxury"):
        assert (f"number.stop_{suffix}", 40.0) in written
        assert (f"number.start_{suffix}", 35.0) in written
    assert d.read_water_setpoints() == [(40.0, 35.0)] * 3


def test_entitetens_granser_klammer():
    d = _drv({"water_start": "number.start_normal", "water_stop": "number.stop_normal"})
    assert d.WATER_START_RANGE == (35.0, 60.0)
    assert d.WATER_STOP_RANGE == (40.0, 65.0)
    assert d.set_water_stop_temp(10.0)
    assert ("number.stop_normal", 40.0) in WRITES


def test_utan_mappning_skrivs_ingenting():
    d = _drv({"water_temp": "sensor.bt7"})
    assert d.set_water_stop_temp(40.0) is False
    assert d.set_water_start_temp(35.0) is False
    assert WRITES == [] and d.read_water_setpoints() is None
