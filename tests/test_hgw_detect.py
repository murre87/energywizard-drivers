"""Tester för HGW-detektion på Thermia (Husdata H66 + ThermIQ, #587)."""
from types import SimpleNamespace
from drivers import host
from drivers.hgw_detect import HgwDetector, detect_thermiq_hgw


class _FakeHA:
    def __init__(self, states):
        self._states = states

    def _get_numeric_state(self, entity_id):
        return self._states.get(entity_id)


def test_hgw_detects_rising_water_during_space_heating():
    d = HgwDetector()
    t = 1_000_000.0
    # Startar husvärme med VV 54 °C, hetgas 75 °C -> inte aktivt före temperaturökning
    assert d.update(1, 0, 54.0, 75.0, now_ts=t) == 0
    assert d.update(1, 0, 54.0, 75.0, now_ts=t + 60) == 0
    # VV stiger till 55 °C under husvärme -> HGW aktiv
    assert d.update(1, 0, 55.0, 75.0, now_ts=t + 120) == 1
    # Hålls aktiv medan VV ligger kvar på 55 °C inom hålltiden
    assert d.update(1, 0, 55.0, 76.0, now_ts=t + 300) == 1
    # Stiger vidare till 56 °C -> fortsatt aktiv och förlänger hålltiden
    assert d.update(1, 0, 56.0, 77.0, now_ts=t + 600) == 1
    # Kompressor stannar -> direkt 0
    assert d.update(0, 0, 56.0, 60.0, now_ts=t + 660) == 0


def test_hgw_ignores_dedicated_hot_water_and_post_vv_grace():
    d = HgwDetector()
    t = 2_000_000.0
    # Vanlig varmvattenkörning (växelventil = 1) är INTE HGW
    assert d.update(1, 1, 50.0, 80.0, now_ts=t) == 0
    assert d.update(1, 1, 58.0, 85.0, now_ts=t + 300) == 0
    # Direkt efter växling tillbaka till husvärme (inom 10 min karenstid): eftervärme ger inte HGW
    assert d.update(1, 0, 58.0, 80.0, now_ts=t + 360) == 0
    assert d.update(1, 0, 59.0, 80.0, now_ts=t + 420) == 0
    # Efter karenstiden (10 min): ny stigning räknas som HGW
    assert d.update(1, 0, 59.0, 80.0, now_ts=t + 960) == 0
    assert d.update(1, 0, 60.0, 80.0, now_ts=t + 1020) == 1


def test_hgw_requires_hot_gas_above_water_temp():
    d = HgwDetector()
    t = 3_000_000.0
    assert d.update(1, 0, 60.0, 63.0, now_ts=t) == 0
    # Hetgas bara 3 °C över VV -> fysikaliskt omöjligt att värma via hetgas
    assert d.update(1, 0, 61.0, 64.0, now_ts=t + 60) == 0


def test_hgw_exits_on_water_drawdown():
    d = HgwDetector()
    t = 4_000_000.0
    assert d.update(1, 0, 55.0, 80.0, now_ts=t) == 0
    assert d.update(1, 0, 56.0, 80.0, now_ts=t + 60) == 1
    # Någon duschar -> VV sjunker -> HGW släpper direkt
    assert d.update(1, 0, 54.0, 80.0, now_ts=t + 120) == 0


def test_thermiq_hgw_detection():
    assert detect_thermiq_hgw(1, 0, 1, 68.0, 60.0) == 1
    assert detect_thermiq_hgw(1, 0, 1, 61.0, 60.0) == 0   # under 2 °C marginal
    assert detect_thermiq_hgw(1, 1, 1, 70.0, 60.0) == 0   # vanlig VV-körning
    assert detect_thermiq_hgw(0, 0, 1, 70.0, 60.0) == 0   # kompressor av
    assert detect_thermiq_hgw(1, 0, 0, 70.0, 60.0) == 0   # HGW ej installerat
    assert detect_thermiq_hgw(1, 0, None, None, 60.0) is None


def test_thermiq_driver_reports_hgw_running():
    fake = _FakeHA({
        "binary_sensor.thermiq_mqtt_vp1_compressor_on": 1,
        "binary_sensor.thermiq_mqtt_vp1_hotwaterproduction_on": 0,
        "binary_sensor.thermiq_mqtt_vp1_opt_hgw_installed": 1,
        "sensor.thermiq_mqtt_vp1_hgw_water_t": 72.0,
        "sensor.thermiq_mqtt_vp1_boiler_t": 58.0,
    })
    host.bind(
        homeassistant=fake,
        hot_water_observation=SimpleNamespace(temperature=lambda *a, **kw: None),
    )
    try:
        from drivers.heatpump_thermiq import ThermIQHeatPumpDriver
        data = ThermIQHeatPumpDriver("vp1").read_sensors()
        assert data["hgw_running"] == 1
    finally:
        host.unbind()
