"""#977: saknade fält är None (aldrig 0/G3-index), kartrapport för verifieringen."""
from unittest.mock import Mock

import pytest

from drivers import host


class _NoShadow:
    active = staticmethod(lambda: False)
    record = staticmethod(lambda what, detail="": None)


@pytest.fixture()
def pump(monkeypatch):
    monkeypatch.setattr(host, "shadow", _NoShadow)
    from drivers import thermia_pump
    monkeypatch.setattr(thermia_pump, "PUMP_IPS", ["h66.test"])
    monkeypatch.setattr(thermia_pump, "_active_ip_index", 0)
    monkeypatch.setattr(thermia_pump, "_map_checked", {"h66.test"})
    monkeypatch.setattr(thermia_pump, "_map_cache", {})
    monkeypatch.setattr(thermia_pump, "_page_cache", {})
    monkeypatch.setattr(thermia_pump, "_RETRY_PAUSE_S", 0)
    import time
    monkeypatch.setattr(thermia_pump, "_limits_cache",
                        {"at": time.time(), "ip": "h66.test", "limits": {}})
    return thermia_pump


def _g3_page(pump):
    regs = {g3: {"kind": kind, "name": want.title(), "range": None}
            for kind, want, g3 in pump._FIELDS.values()}
    return {"controller": "Thermia Diplomat", "firmware": "360301", "registers": regs}


def _without_brine(pump):
    page = _g3_page(pump)
    regs = {i: r for i, r in page["registers"].items() if "brine" not in r["name"].lower()}
    regs[2] = regs.pop(4)          # utegivaren på brine-in:s gamla G3-index
    return {**page, "registers": regs}


def test_g3_report_is_verified(pump):
    rep = pump.register_map_report(_g3_page(pump))
    assert rep["status"] == "verifierad" and rep["sharp_blocked"] is False
    assert rep["missing_fields"] == [] and rep["problems"] == []


def test_air_water_without_brine_missing_not_zero(pump, monkeypatch):
    page = _without_brine(pump)
    resolved = pump.resolve_register_map(page)
    assert resolved and "brine_in_temp" not in resolved
    assert resolved["outdoor_temp"] == 2
    assert pump.check_register_map(page) == []
    rep = pump.register_map_report(page)
    assert rep["status"] == "lasverifierad" and rep["sharp_blocked"] is False
    assert "brine_in_temp" in rep["missing_fields"]

    monkeypatch.setattr(pump, "_map_cache", {"h66.test": resolved})
    regs = [0] * 60
    regs[resolved["forward_temp"]] = 340
    regs[resolved["outdoor_temp"]] = 60
    client = Mock()
    client.read_input_registers.return_value = Mock(registers=regs, isError=lambda: False)
    client.read_holding_registers.return_value = Mock(registers=[0] * 30, isError=lambda: False)
    monkeypatch.setattr(pump, "_get_client", lambda: client)
    d = pump.read_sensors()
    assert d["brine_in_temp"] is None and d["brine_pump_speed"] is None
    assert d["outdoor_temp"] == 6.0 and d["forward_temp"] == 34.0


def test_pool_shift_report_is_read_verified(pump):
    page = _g3_page(pump)
    regs = {(i + 1 if r["kind"] == "Input" and i >= 7 else i): r
            for i, r in page["registers"].items()}
    regs[7] = {"kind": "Input", "name": "Pool", "range": None}
    rep = pump.register_map_report({**page, "registers": regs})
    assert rep["status"] == "lasverifierad" and rep["shifted_fields"]
    assert pump.resolve_register_map({**page, "registers": regs})["hot_gas_temp"] == 8


def test_unverified_map_blocks_sharp(pump):
    page = _g3_page(pump)
    regs = {i: r for i, r in page["registers"].items() if "outdoor" not in r["name"].lower()}
    rep = pump.register_map_report({**page, "registers": regs})
    assert rep["status"] == "overifierad" and rep["sharp_blocked"] is True
    assert rep["problems"]
    assert pump.register_map_report({"registers": {}})["sharp_blocked"] is True


def test_write_to_missing_field_never_uses_g3_index(pump, monkeypatch, capsys):
    resolved = pump.resolve_register_map(_without_brine(pump))
    resolved.pop("room_temp_setpoint")
    monkeypatch.setattr(pump, "_map_cache", {"h66.test": resolved})
    client = Mock()
    monkeypatch.setattr(pump, "_get_client", lambda: client)
    assert pump.set_room_temp(180) is False
    assert not client.write_register.called
    assert "finns inte" in capsys.readouterr().out
