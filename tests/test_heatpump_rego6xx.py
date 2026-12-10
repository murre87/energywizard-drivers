"""Enhetstester för Rego6xxHeatPumpDriver mot falsk värd."""
import types

import pytest

from drivers import host


class _FakeHA:
    def __init__(self, states=None):
        self._states_cache = {}
        self.writes = []
        for k, v in (states or {}).items():
            self._states_cache[k] = v if isinstance(v, dict) else {"state": str(v)}

    def _get_raw_state(self, ent):
        row = self._states_cache.get(ent)
        return None if row is None else row.get("state")

    def _get_numeric_state(self, ent):
        raw = self._get_raw_state(ent)
        if raw in (None, "unknown", "unavailable", ""):
            return None
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None

    def set_number(self, ent, value):
        self.writes.append((ent, value))
        return True


class _FakeShadow:
    def __init__(self, active=False):
        self._active = active
        self.records = []

    def active(self):
        return self._active

    def record(self, label, detail):
        self.records.append((label, detail))


@pytest.fixture
def fake_host():
    def bind(states=None, shadow_active=False):
        ha = _FakeHA(states)
        sh = _FakeShadow(shadow_active)
        hwo = types.SimpleNamespace(temperature=lambda val, ts=None, src=None: {"value": val, "ts": ts, "src": src})
        host.bind(homeassistant=ha, shadow=sh, hot_water_observation=hwo)
        from drivers.heatpump_rego6xx import Rego6xxHeatPumpDriver
        return Rego6xxHeatPumpDriver, ha, sh
    yield bind
    host.unbind()


def test_offset_normal_required(fake_host):
    Rego6xxHeatPumpDriver, _, _ = fake_host()
    with pytest.raises(ValueError):
        Rego6xxHeatPumpDriver(entities={}, cfg={})
    with pytest.raises(ValueError):
        Rego6xxHeatPumpDriver(entities={}, cfg={"offset_normal": True})
    with pytest.raises(ValueError):
        Rego6xxHeatPumpDriver(entities={}, cfg={"offset_normal": float("nan")})


def test_read_sensors_and_power(fake_host):
    Rego6xxHeatPumpDriver, _, _ = fake_host({
        "sensor.indoor": "21.0",
        "sensor.hot_water": {"state": "50.0", "last_reported": "2026-12-10T10:00:00Z"},
        "binary_sensor.compressor": "on",
        "binary_sensor.add_3kw": "on",
        "sensor.add_pct": "50",
    })
    drv = Rego6xxHeatPumpDriver(
        entities={
            "indoor_temp": "sensor.indoor",
            "water_temp": "sensor.hot_water",
            "compressor": "binary_sensor.compressor",
            "additional_heat_3kw": "binary_sensor.add_3kw",
            "add_heat_power_percent": "sensor.add_pct",
        },
        cfg={"offset_normal": 0.0, "compressor_w": 1800},
    )
    out = drv.read_sensors()
    assert out["indoor_temp"] == 21.0
    assert out["water_temp"] == 50.0
    assert out["compressor_running"] is True
    assert out["compressor_power_w"] == 3300.0


def test_curve_offset_uses_offset_normal(fake_host):
    Rego6xxHeatPumpDriver, ha, _ = fake_host()
    drv = Rego6xxHeatPumpDriver(
        entities={"curve_offset": "number.heat_curve_fine_adj"},
        cfg={"offset_normal": 1.5, "offset_min": -3.0, "offset_max": 4.0},
    )
    assert drv.reset_curve_offset() is True
    assert ha.writes[-1] == ("number.heat_curve_fine_adj", 1.5)
    assert drv.set_curve_offset(2.0) is True
    assert ha.writes[-1] == ("number.heat_curve_fine_adj", 3.5)
    assert drv.set_curve_offset(5.0) is True
    assert ha.writes[-1] == ("number.heat_curve_fine_adj", 4.0)


def test_room_target_and_dhw_hysteresis(fake_host):
    Rego6xxHeatPumpDriver, ha, _ = fake_host({
        "number.curve_infl": "2",
        "number.hw_hyst": "6.0",
    })
    drv = Rego6xxHeatPumpDriver(
        entities={
            "room_target": "number.room_target",
            "curve_infl": "number.curve_infl",
            "hot_water_target": "number.hw_target",
            "hot_water_hysteresis": "number.hw_hyst",
        },
        cfg={"offset_normal": 0.0, "curve_infl_min": 1},
    )
    assert drv.set_room_temp(21.5) is True
    assert drv.set_water_stop_temp(52.0) is True
    assert ha.writes == [("number.room_target", 21.5), ("number.hw_target", 49.0)]
