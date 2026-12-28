"""FtwBatteryDriver.read_state: batterinivån ur FTW-drivrutinernas egen datamodell.

Lua-drivrutinerna (saj, solax, deye-svk, sigenergy, alphaess, varta, victron_mqtt ...) skickar batterinivån som
battery.SoC_nom_fract, en andel 0..1 (Sourcefuls datamodell). Omslaget läste bara "soc", så batterinivån blev alltid
tom för dem. Sett på en riktig SAJ HS3 (2026-12-05): drivrutinen skickade SoC_nom_fract = 0.778, omslaget gav None.
"""
import math

import pytest

from drivers import ftw_device


def _driver(battery):
    drv = ftw_device.FtwBatteryDriver.__new__(ftw_device.FtwBatteryDriver)
    drv.capacity_kwh = 10.0
    drv._name = "saj"

    class Dev:
        emits = {"battery": battery}

        def fresh(self, kind=None, max_age=120):
            return True
    drv._dev = Dev()
    return drv


@pytest.mark.parametrize("frac, pct", [(0.778, 77.8), (0.0, 0.0), (1.0, 100.0), (0.005, 0.5)])
def test_soc_nom_fract_blir_procent(frac, pct):
    st = _driver({"W": -8.0, "SoC_nom_fract": frac}).read_state()
    assert st["soc_pct"] == pytest.approx(pct)
    assert st["power_w"] == -8.0


def test_soc_gar_fore_soc_nom_fract():
    """En drivrutin som redan skickar soc (procent) behåller exakt det beteende den hade."""
    assert _driver({"w": 0, "soc": 62.0, "SoC_nom_fract": 0.1}).read_state()["soc_pct"] == 62.0
    assert _driver({"w": 0, "soc": 0.5}).read_state()["soc_pct"] == 50.0


@pytest.mark.parametrize("frac", [None, True, "0.5", math.nan, -0.1, 1.5, 77.8])
def test_ogiltig_soc_nom_fract_ger_ingen_batteriniva(frac):
    """Utanför 0..1 eller fel typ: ingen gissning (77.8 är redan procent, inte en andel)."""
    battery = {"W": 0}
    if frac is not None:
        battery["SoC_nom_fract"] = frac
    assert _driver(battery).read_state()["soc_pct"] is None


def test_gammal_avlasning_ger_ingen_batteriniva():
    drv = _driver({"W": -8.0, "SoC_nom_fract": 0.778})
    drv._dev.fresh = lambda kind=None, max_age=120: False
    assert drv.read_state()["soc_pct"] is None and drv.read_state()["power_w"] is None
