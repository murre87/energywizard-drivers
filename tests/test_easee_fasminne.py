"""2026-12-13: Carport blev kvar på 1-fas efter solladdningen. Drivrutinens minne av senast satta fasläge fanns bara i RAM och
nollades vid varje omstart, och fassensorn (single/three/auto) lästes som tal så att hela läsningen fallerade. Nu läses
fasläget som text, minnet sparas på disk och ett obegripligt sensorvärde faller tillbaka på minnet."""
import json

import pytest

from drivers import host, ha_easee
from test_brands_fake_host import FakeHA


@pytest.mark.parametrize("value,expected", [
    ("single", 1), ("Single", 1), ("SinglePhase", 1), ("1", 1), (1, 1), ("1_phase", 1),
    ("three", 3), ("ThreePhase", 3), ("3", 3), (3, 3), ("auto", 3), ("3_phase", 3),
    (None, None), ("", None), ("unknown", None),
])
def test_phase_count(value, expected):
    assert ha_easee.phase_count(value) == expected


@pytest.fixture
def easee(tmp_path, monkeypatch):
    path = tmp_path / "easee-phase-state.json"
    monkeypatch.setenv("EW_EASEE_PHASE_STATE_PATH", str(path))
    monkeypatch.setattr(ha_easee, "_PHASE_STATE", {})
    monkeypatch.setattr(ha_easee, "_PHASE_LOADED", False)
    f = FakeHA(states={"sensor.s": "charging"})
    host.bind(homeassistant=f)
    yield f, path
    host.unbind()


def test_fasminnet_överlever_omstart(easee, monkeypatch):
    f, path = easee
    assert ha_easee.set_phases("EH1", 1) is True
    assert json.loads(path.read_text()) == {"EH1": "SinglePhase"}
    monkeypatch.setattr(ha_easee, "_PHASE_STATE", {})
    monkeypatch.setattr(ha_easee, "_PHASE_LOADED", False)
    assert ha_easee.read_charger({"status": "sensor.s"}, "EH1")["phases"] == "SinglePhase"


def test_fassensorn_läses_som_text_och_går_före_minnet(easee):
    f, path = easee
    ha_easee.set_phases("EH1", 3)
    f.states["sensor.fas"] = "single"
    assert ha_easee.read_charger({"status": "sensor.s", "phases": "sensor.fas"}, "EH1")["phases"] == "single"


def test_obegriplig_sensor_faller_tillbaka_på_minnet(easee):
    f, path = easee
    ha_easee.set_phases("EH1", 1)
    f.states["sensor.fas"] = "unknown 7"
    assert ha_easee.read_charger({"status": "sensor.s", "phases": "sensor.fas"}, "EH1")["phases"] == "SinglePhase"


def test_trasig_fil_ger_okänt_läge(easee):
    f, path = easee
    path.write_text("{inte json")
    assert ha_easee.read_charger({"status": "sensor.s"}, "EH1")["phases"] is None
