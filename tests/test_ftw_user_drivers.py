"""Egna FTW-drivrutiner (EW_FTW_USER_DRIVERS) och Lua-sandlådan som måste hålla innan de körs."""
import os

import pytest

from drivers import ftw_device, lua_host

MIN = 'PROTOCOL = "http"\nDRIVER = {id = "x", name = "X"}\nfunction driver_init(c) end\nfunction driver_poll() return 5000 end\n'


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    builtin, own = tmp_path / "ftw_drivers", tmp_path / "egna"
    builtin.mkdir()
    own.mkdir()
    (builtin / "sungrow.lua").write_text(MIN)
    monkeypatch.setattr(ftw_device, "FTW_DIR", str(builtin))
    monkeypatch.setenv(ftw_device.USER_DIR_ENV, str(own))
    return builtin, own


def test_utan_mapp_bara_inbyggda(dirs, monkeypatch):
    monkeypatch.delenv(ftw_device.USER_DIR_ENV)
    assert ftw_device.user_drivers() == []
    assert ftw_device.available() == ["sungrow"]


def test_egen_drivrutin_syns_och_hittas(dirs):
    builtin, own = dirs
    (own / "min-vaxelriktare.lua").write_text(MIN)
    assert ftw_device.user_drivers() == ["min-vaxelriktare"]
    assert ftw_device.available() == ["min-vaxelriktare", "sungrow"]
    assert ftw_device.resolve("min-vaxelriktare") == (str(own / "min-vaxelriktare.lua"), True)


def test_inbyggd_gar_fore_egen_med_samma_namn(dirs):
    builtin, own = dirs
    (own / "sungrow.lua").write_text(MIN)
    assert ftw_device.user_drivers() == []
    assert ftw_device.resolve("sungrow") == (str(builtin / "sungrow.lua"), False)


def test_lankar_jattefiler_och_konstiga_namn_hoppas_over(dirs, tmp_path):
    builtin, own = dirs
    secret = tmp_path / "hemligt.lua"
    secret.write_text(MIN)
    os.symlink(secret, own / "lank.lua")
    (own / "stor.lua").write_text("-- " + "x" * ftw_device.USER_MAX_BYTES)
    (own / ".dold.lua").write_text(MIN)
    (own / "mapp.lua").mkdir()
    assert ftw_device.user_drivers() == []
    for name in ("lank", "stor", ".dold", "mapp", "../hemligt"):
        with pytest.raises(ValueError):
            ftw_device.resolve(name)


def test_lankad_mapp_anvands_inte(dirs, tmp_path, monkeypatch):
    builtin, own = dirs
    (own / "egen.lua").write_text(MIN)
    link = tmp_path / "lankad"
    os.symlink(own, link)
    monkeypatch.setenv(ftw_device.USER_DIR_ENV, str(link))
    assert ftw_device.user_drivers() == []


ESCAPES = {
    "python_builtins": "return python.builtins.__import__('os').getcwd()",
    "python_eval": "return python.eval('1')",
    "attribut": "return host.log.__globals__",
    "attribut_utan_understreck": "return host.log.real",
    "load": "return load('return 1')()",
    "bytekod": "return string.dump(function() end)",
    "os": "return os.getenv('HOME')",
    "io": "return io.open('/etc/passwd')",
    "require": "return require('x')",
    "debug": "return debug.getinfo(1)",
}


@pytest.mark.parametrize("code", ESCAPES.values(), ids=ESCAPES.keys())
def test_sandladan_haller(tmp_path, code):
    path = tmp_path / "flykt.lua"
    path.write_text(MIN + f"function attempt() return pcall(function() {code} end) end\n")
    drv = lua_host.LuaDriver(str(path), host="127.0.0.1")
    ok, _ = drv.L.globals().attempt()
    assert ok is False


def test_vanliga_lua_funktioner_finns_kvar(tmp_path):
    path = tmp_path / "ok.lua"
    path.write_text(MIN + 'function attempt() return string.format("%d", math.floor(2.7)) .. tostring(#table.concat({"a","b"})) .. host.json_decode(\'{"a":1}\').a end\n')
    drv = lua_host.LuaDriver(str(path), host="127.0.0.1")
    assert drv.L.globals().attempt() == "221"
