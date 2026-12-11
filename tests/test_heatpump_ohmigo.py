"""Tester för OhmigoHeatPumpDriver (falsk utetemperatur i Home Assistant, #600)."""
import types

from drivers import host


class _FakeHA:
    def __init__(self, states=None):
        self._states_cache = {k: {"state": str(v)} for k, v in (states or {}).items() if v is not None}
        self.calls = []

    def _get_numeric_state(self, ent):
        row = self._states_cache.get(ent)
        if not row:
            return None
        try:
            return float(row["state"])
        except (TypeError, ValueError):
            return None

    def call_service(self, domain, service, data):
        self.calls.append((domain, service, data))
        return True


def _make(states=None, **kw):
    ha = _FakeHA(states)
    host.bind(homeassistant=ha, hot_water_observation=types.SimpleNamespace(temperature=lambda v: None))
    from drivers.heatpump_ohmigo import OhmigoHeatPumpDriver
    drv = OhmigoHeatPumpDriver(
        entities={
            "fake_outdoor_temp": "number.ohmigo_outdoor_temp",
            "outdoor_temp": "sensor.real_outdoor_temp",
            "indoor_temp": "sensor.indoor_temp",
        },
        **kw,
    )
    return drv, ha


def test_ohmigo_forvarmer_och_bromsar_med_sakerhetsklamp():
    d, _ = _make(neutral_room_temp=21.0, gain=2.5, max_boost_c=5.0, max_brake_c=12.0, min_fake_temp=-15.0, max_fake_temp=25.0)
    assert d.compute_fake_outdoor(21.0, 0.0) == 0.0
    assert d.compute_fake_outdoor(22.0, 0.0) == -2.5
    # Stark förvärmning klampas till max -5.0 °C (elpatron-skydd!)
    assert d.compute_fake_outdoor(25.0, 0.0) == -5.0
    # Kallt ute klampas av min_fake_temp (-15.0 °C)
    assert d.compute_fake_outdoor(23.0, -13.0) == -15.0
    # Dyr el -> högre falsk utetemp (bromsar pumpen)
    assert d.compute_fake_outdoor(19.0, 0.0) == 5.0
    assert d.compute_fake_outdoor(15.0, 0.0) == 12.0
    assert d.compute_fake_outdoor(15.0, 18.0) == 25.0


def test_ohmigo_skriver_inte_utan_verklig_utetemp_failsafe():
    d, ha = _make({})
    assert d.set_room_temp(22.0, now=1000.0) is False
    assert ha.calls == []


def test_ohmigo_skriver_via_number_set_value_och_respekterar_intervall():
    d, ha = _make({"sensor.real_outdoor_temp": 2.0, "sensor.indoor_temp": 21.0}, min_interval_s=300.0, keepalive_s=1800.0)
    assert d.set_room_temp(22.0, now=1000.0) is True
    assert ha.calls == [("number", "set_value", {"entity_id": "number.ohmigo_outdoor_temp", "value": -0.5})]
    # Inom 5 min -> ingen ny skrivning
    assert d.set_room_temp(19.0, now=1100.0) is True
    assert len(ha.calls) == 1
    # Efter 5 min med ny temp -> ny skrivning: 2.0 - (19.0 - 21.0) * 2.5 = 7.0 °C
    assert d.set_room_temp(19.0, now=1400.0) is True
    assert ha.calls[-1] == ("number", "set_value", {"entity_id": "number.ohmigo_outdoor_temp", "value": 7.0})
