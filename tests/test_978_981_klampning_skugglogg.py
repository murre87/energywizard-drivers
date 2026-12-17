"""#978 + #981 (energywizard): drivrutinerna ska inte ljuga eller avvisas i onödan.

#978: varje Thermia-setter klampas mot registrets egna gränser (CurveL 22-56 °C,
CurveR 40-85 °C, rumsbörvärde 10-29 °C, varmvatten stopp 30-65/start 29-55,
driftläge 0-4, rumsgivarpåverkan 0-10) i stället för att avvisas med ❌ i
_write_value_ok (telemetriärende, ingen skrivning). Den gamla gemensamma
kurvgränsen 20-60 °C var fel åt båda hållen.
#981: Easee-drivrutinens egen logg säger 'skickades INTE' i skuggläge även när
den anropas förbi cores skuggspärr, och returnerar False (inget skickades).
"""
import pytest

from drivers import host


class _Shadow:
    active = staticmethod(lambda: True)
    record = staticmethod(lambda what, detail="": None)


@pytest.fixture
def pump(monkeypatch):
    host.bind(shadow=_Shadow)
    from drivers import thermia_pump
    writes = []
    monkeypatch.setattr(thermia_pump, "_live_limits", lambda: {})
    monkeypatch.setattr(thermia_pump, "_reg", lambda field: thermia_pump._FIELDS[field][2])
    monkeypatch.setattr(thermia_pump, "_write_holding",
                        lambda reg, value, field=None: writes.append((reg, value, field)) or True)
    yield thermia_pump, writes
    host.unbind()


def test_978_varmekurvan_klampas_per_kurva(pump, capsys):
    tp, writes = pump
    assert tp.set_heat_curve(left_c=60.0, right_c=30.0) is True
    assert writes == [(17, 560, "heat_curve_left"), (18, 400, "heat_curve_right")]
    writes.clear()
    assert tp.set_heat_curve(left_c=10.0, right_c=90.0) is True
    assert writes == [(17, 220, "heat_curve_left"), (18, 850, "heat_curve_right")]
    writes.clear()
    assert tp.set_heat_curve(right_c=70.0) is True     # CurveR tar emot 70, gamla taket 60 kapade
    assert writes == [(18, 700, "heat_curve_right")]
    out = capsys.readouterr().out
    assert "⚠️" in out and "❌" not in out


def test_978_ovriga_settrar_klampas_mot_registret(pump, capsys):
    tp, writes = pump
    assert tp.set_room_temp(50) is True                 # 5,0 °C i tiondelar -> golvet 10 °C
    assert tp.set_room_temp(350) is True
    assert tp.set_water_stop_temp(10.0) is True
    assert tp.set_water_stop_temp(99.0) is True
    assert tp.set_water_start_temp(10.0) is True
    assert tp.set_water_start_temp(99.0) is True
    assert tp.set_operating_mode(9) is True
    assert tp.set_room_sensor_influence(99.0) is True
    assert writes == [
        (15, 100, "room_temp_setpoint"), (15, 290, "room_temp_setpoint"),
        (13, 300, "water_setpoint"), (13, 650, "water_setpoint"),
        (20, 290, "water_start_temp"), (20, 550, "water_start_temp"),
        (14, 40, "operating_mode"), (16, 100, "room_sensor_influence"),
    ]
    assert "❌" not in capsys.readouterr().out


def test_978_inom_granserna_oförändrat_och_nan_skrivs_inte(pump):
    tp, writes = pump
    assert tp.set_room_temp(210) is True
    assert tp.set_heat_curve(left_c=35.0, right_c=55.0) is True
    assert writes == [(15, 210, "room_temp_setpoint"),
                      (17, 350, "heat_curve_left"), (18, 550, "heat_curve_right")]
    writes.clear()
    assert tp.set_water_start_temp(float("nan")) is False
    assert tp.set_room_temp(float("nan")) is False
    assert writes == []


def test_978_drivrutinen_anger_rumsintervallet(monkeypatch, capsys):
    import types
    host.bind(hot_water_observation=types.SimpleNamespace(temperature=lambda v, *a, **k: v))
    from drivers import heatpump_thermia
    d = heatpump_thermia.ThermiaHusdataHeatPumpDriver()
    assert d.ROOM_TARGET_RANGE == (10.0, 29.0)         # core room_setpoint läser det härifrån
    seen = []
    monkeypatch.setattr(heatpump_thermia.pump, "set_room_temp", lambda raw: seen.append(raw) or True)
    assert d.set_room_temp(5.0) is True and seen == [100]
    assert "⚠️" in capsys.readouterr().out
    host.unbind()


class _Blocked:
    shadow_blocked = True


class _FakeHA:
    def __init__(self):
        self.calls = []

    def post_service(self, path, payload, timeout=5):
        self.calls.append((path, payload))
        return _Blocked()

    def report_failure(self, text, err):
        raise AssertionError(text)


def test_981_easee_loggen_ljuger_inte_forbi_core(capsys):
    from drivers import charger_easee, ha_easee
    fake = _FakeHA()
    host.bind(homeassistant=fake)
    try:
        assert ha_easee.set_dynamic_limit("EH1", 8) is False
        assert ha_easee.set_phases("EH1", 3) is False
        assert ha_easee.turn_on("EH1", "switch.box") is False
        assert ha_easee.turn_off("EH1", "switch.box") is False
        drv = charger_easee.EaseeChargerDriver(id="EH1", enable_switch="switch.box")
        assert drv._switch(False) is False
        assert drv._switch(True) is False
    finally:
        host.unbind()
    out = capsys.readouterr().out
    assert out.count("skickades INTE") == 6
    assert "skickade 'turn_off'" not in out and "skickade 'turn_on'" not in out
    assert "satt till" not in out
