"""#644: NIBE S1156 via Home Assistant. Driftprioritering (14950) och momentan effekt (22130) säger om pumpens el
just nu är värme, varmvatten eller övrigt. Körs mot en falsk värd, utan motorn."""
import types

import pytest

from drivers import host, pump_duty


def test_texten_fran_nibe():
    assert pump_duty.classify("Varmvatten") == "hot_water"
    assert pump_duty.classify("Varvatten") == "hot_water"
    assert pump_duty.classify("Värme") == "heat"
    assert pump_duty.classify("Hot water") == "hot_water"
    assert pump_duty.classify("Heating") == "heat"
    assert pump_duty.classify("Pool") == "other"
    assert pump_duty.classify("Värme och varmvatten") is None
    assert pump_duty.classify("Av") is None
    assert pump_duty.classify("unknown") is None
    assert pump_duty.classify("") is None


def test_lag_effekt_ar_ovrigt_och_noll_delas_inte():
    assert pump_duty.assign("heat", 963) == "heat"
    assert pump_duty.assign("hot_water", 963) == "hot_water"
    assert pump_duty.assign("heat", 40) == "other"
    assert pump_duty.assign("other", 800) == "other"
    assert pump_duty.assign("heat", 0) is None
    assert pump_duty.assign(None, 963) is None
    assert pump_duty.assign("heat", None) is None


STATES = {"sensor.momentan_anvand_effekt_22130": {"state": "963", "attributes": {"unit_of_measurement": "W"}},
          "sensor.driftprioritering_eb100_ep14_14950": {"state": "Varmvatten", "attributes": {}},
          "sensor.ute": {"state": "3", "attributes": {}},
          "sensor.varme_w": {"state": "1000", "attributes": {"unit_of_measurement": "W"}},
          "sensor.vv_w": {"state": "200", "attributes": {"unit_of_measurement": "W"}}}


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

    def get_power_w(self, e):
        return self._get_numeric_state(e)

    def __getattr__(self, name):          # allt annat drivrutinen läser: inget värde
        return lambda *a, **k: None


@pytest.fixture(autouse=True)
def fake_host():
    host.bind(homeassistant=FakeHA(), hot_water_observation=types.SimpleNamespace(temperature=lambda *a, **k: None),
              pump_shadow=types.SimpleNamespace(allowed=lambda hp: True))
    yield
    host.unbind()


def _drv(**entities):
    from drivers.heatpump_ha_entities import HaEntitiesHeatPumpDriver      # efter bind: heatpump.py hämtar temperature ur värden
    return HaEntitiesHeatPumpDriver({"outdoor_temp": "sensor.ute", **entities})


def test_drivrutinen_sager_varmvatten_vid_963_w():
    out = _drv(power_w="sensor.momentan_anvand_effekt_22130",
               duty="sensor.driftprioritering_eb100_ep14_14950").read_sensors()
    assert out["compressor_power_w"] == 963.0
    assert out["pump_duty"] == "hot_water"


def test_utan_lage_eller_med_tva_effektgivare_delas_inget():
    only_power = _drv(power_w="sensor.momentan_anvand_effekt_22130").read_sensors()
    split_meters = _drv(power_w=["sensor.varme_w", "sensor.vv_w"],
                        duty="sensor.driftprioritering_eb100_ep14_14950").read_sensors()
    assert only_power["compressor_power_w"] == 963.0 and only_power["pump_duty"] is None
    assert split_meters["compressor_power_w"] == 1200.0 and split_meters["pump_duty"] is None
