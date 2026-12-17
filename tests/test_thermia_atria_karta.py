"""Atria Optimum (äldre Thermia, Rego) via Husdata H66: extra Pool-register förskjuter kartan +1/+2
mot Diplomat Optimum G3. Uppmätt på Antons Atria Optimum 8 kW luft/vatten 2008, H66 firmware 360801,
2026-12-16 (energywizard #974/#975-rundan). Kartan väljs efter namnen i gatewayens registerlista;
G3-kartan ska vara exakt oförändrad."""
from unittest.mock import MagicMock

import pytest

from drivers import host


class _NoShadow:
    active = staticmethod(lambda: False)
    record = staticmethod(lambda what, detail="": None)


# Antons H66-startsida (registerlista), avskriven 2026-12-16.
ATRIA_PAGE = {"controller": "Thermia Diplomat", "firmware": "360801", "registers": {
    0: {"kind": "Input", "name": "Radiator Return"}, 1: {"kind": "Input", "name": "Radiator Forward"},
    2: {"kind": "Input", "name": "Brine in/Evaporator"}, 3: {"kind": "Input", "name": "Brine out/Condenser"},
    4: {"kind": "Input", "name": "Outdoor"}, 5: {"kind": "Input", "name": "Indoor"},
    6: {"kind": "Input", "name": "Warm water 1 / Top"}, 7: {"kind": "Input", "name": "Pool"},
    8: {"kind": "Input", "name": "Pressure tube"}, 9: {"kind": "Input", "name": "Cooling"},
    10: {"kind": "Input", "name": "Degree min/integral"}, 11: {"kind": "Input", "name": "Heating setpoint"},
    12: {"kind": "Input", "name": "Circ pump speed 0W"}, 13: {"kind": "Input", "name": "Brine pump speed 0W"},
    14: {"kind": "Hold", "name": "Warm Water stop temp", "range": (30.0, 65.0)},
    15: {"kind": "Hold", "name": "Operating mode", "range": (0.0, 4.0)},
    16: {"kind": "Hold", "name": "Room temp setpoint", "range": (10.0, 29.0)},
    17: {"kind": "Hold", "name": "Room sensor influence", "range": (0.0, 10.0)},
    18: {"kind": "Hold", "name": "Heat set 1, CurveL", "range": (22.0, 56.0)},
    19: {"kind": "Hold", "name": "Heat set 2, CurveR", "range": (40.0, 85.0)},
    20: {"kind": "Hold", "name": "Heating setpnt./start", "range": (0.0, 41.0)},
    21: {"kind": "Hold", "name": "Warm Water start temp", "range": (29.0, 55.0)},
    22: {"kind": "Hold", "name": "Cooling temp setpoint", "range": (0.0, 40.0)},
    23: {"kind": "Hold", "name": "Outdoor temp offset", "range": (-5.0, 5.0)},
    24: {"kind": "Hold", "name": "External control", "range": (1.0, 10.0)},
    25: {"kind": "Hold", "name": "Pool temp setpoint", "range": (5.0, 40.0)},
    27: {"kind": "Input", "name": "Compressor 0W"}, 28: {"kind": "Input", "name": "Add heat step 1 0W"},
    29: {"kind": "Input", "name": "Add heat step 2 0W"}, 30: {"kind": "Input", "name": "Pump Cold circuit 0W"},
    31: {"kind": "Input", "name": "Pump Radiator 0W"}, 32: {"kind": "Input", "name": "Switch valve 1"},
    33: {"kind": "Input", "name": "Add heat status 0W"}, 34: {"kind": "Input", "name": "Alarm"},
    35: {"kind": "Input", "name": "Alarm Code"}, 36: {"kind": "Input", "name": "Compr. Runtime"},
    37: {"kind": "Input", "name": "Aux runtime"}, 38: {"kind": "Input", "name": "Aux runtime 2"},
    39: {"kind": "Input", "name": "Warm water runtime"}, 40: {"kind": "Input", "name": "Power consumption"},
    41: {"kind": "Input", "name": "Accumulated consumption"},
}}
# Antons riktiga registerläsning 2026-12-16 (endast läsning).
ATRIA_INPUT = [270, 340, 0, 65506, 60, 200, 500, 0, 480, 65136, 65451, 390, 620, 350,
               600, 10, 220, 20, 370, 550, 240, 400, 180, 0, 10, 200, 0,
               1, 0, 0, 1, 1, 0, 0, 0, 0, 47507, 1668, 948, 5394, 0, 0]
ATRIA_HOLD = [600, 10, 220, 20, 370, 550, 240, 400, 180, 0, 10, 200]  # holding 14-25


@pytest.fixture
def pump(monkeypatch):
    host.bind(shadow=_NoShadow)
    from drivers import thermia_pump
    monkeypatch.setattr(thermia_pump, "PUMP_IPS", ["192.0.2.240"])
    monkeypatch.setattr(thermia_pump, "_map_cache", {})
    monkeypatch.setattr(thermia_pump, "_map_checked", set())
    monkeypatch.setattr(thermia_pump, "fetch_home_page", lambda ip, timeout=3.0: ATRIA_PAGE)
    yield thermia_pump
    host.unbind()


def test_atria_kartan_valjs_efter_namn(pump):
    m = pump.resolve_register_map(ATRIA_PAGE)
    assert pump.check_register_map(ATRIA_PAGE) == []
    assert m["calc_forward_temp"] == 11 and m["water_setpoint"] == 14
    assert m["room_temp_setpoint"] == 16 and m["operating_mode"] == 15
    assert m["compressor_running"] == 27 and m["compressor_runtime_h"] == 36
    assert m["alarm_active"] == 34 and m["alarm_code"] == 35
    assert m["aux_runtime_h"] == 37 and m["aux_runtime_2_h"] == 38


def test_g3_kartan_oforandrad(pump):
    g3 = {"registers": {g: {"kind": k, "name": w} for k, w, g in pump._FIELDS.values()}}
    m = pump.resolve_register_map(g3)
    assert all(m[f] == pump._FIELDS[f][2] for f in pump._FIELDS)
    assert pump.check_register_map(g3) == []


def test_annan_styrenhet_varnas(pump):
    assert pump.resolve_register_map({"registers": {0: {"kind": "Input", "name": "GT1"}}}) == {}
    assert pump.check_register_map({"registers": {0: {"kind": "Input", "name": "GT1"}}}) != []


def test_lasning_mot_antons_varden(pump, monkeypatch):
    client = MagicMock()
    client.read_input_registers.return_value = MagicMock(
        registers=ATRIA_INPUT, isError=lambda: False)
    client.read_holding_registers.return_value = MagicMock(
        registers=ATRIA_HOLD, isError=lambda: False)
    monkeypatch.setattr(pump, "_get_client", lambda: client)
    monkeypatch.setattr(pump, "_close_client", lambda c: None)
    d = pump.read_sensors()
    assert d["forward_temp"] == 34.0 and d["outdoor_temp"] == 6.0
    assert d["indoor_temp"] == 20.0 and d["water_temp_top"] == 50.0
    assert d["calc_forward_temp"] == 39.0 and d["degree_minutes"] == -85
    assert d["water_setpoint"] == 60.0 and d["room_temp_setpoint"] == 22.0
    assert d["operating_mode"] == 1 and d["water_start_temp"] == 40.0
    assert d["compressor_running"] == 1 and d["compressor_runtime_h"] == 47507
    assert d["alarm_active"] == 0 and d["cooling_temp"] is None
    # Läsningen täcker hela den förskjutna kartan.
    assert client.read_input_registers.call_args.kwargs["count"] == 42
    hold_call = client.read_holding_registers.call_args.kwargs
    assert hold_call["address"] == 14 and hold_call["count"] == 11


def test_skrivning_till_ratt_atria_register(pump, monkeypatch):
    """Skrivvägarna pekar på Atria-indexen och gränserna är pumpens egna - utan att skicka skarpt
    (klienten är en mock; inget når en riktig pump)."""
    written = []
    client = MagicMock()
    client.write_register.side_effect = lambda address, value, **kw: (
        written.append((address, value)), MagicMock(isError=lambda: False))[1]
    monkeypatch.setattr(pump, "_get_client", lambda: client)
    monkeypatch.setattr(pump.time, "sleep", lambda s: None)
    assert pump.set_room_temp(215) is True          # rum 21,5 -> holding 16, inte G3:s 15
    assert pump.set_water_stop_temp(58) is True     # -> 14
    assert pump.set_operating_mode(1) is True       # -> 15
    assert written == [(16, 215), (14, 580), (15, 10)]
    # #978: utanför pumpens intervall klampas till gränsen (29,0 °C) och skrivs till
    # rätt Atria-register, i stället för att avvisas med ❌ och ingen skrivning.
    assert pump.set_room_temp(350) is True
    assert written[-1] == (16, 290)
