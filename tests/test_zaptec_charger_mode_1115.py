"""EnergyWizard #1115: Zaptec Go via custom-components/zaptec v0.8.x. Sensorn "Charger mode" ger connected_*,
som måste bli samma ord som motorn använder, annars ser den aldrig awaiting_start eller charging.

EnergyWizard #1123: connected_finished är "paused", inte "completed" — Zaptec visar det även när
EnergyWizard själv pausat laddningen (0 A/switch av). Blev det "completed" satte motorn
charge_completed och startade aldrig igen fast bilen var långt ifrån full."""
import pytest

from drivers.charger_generic import normalize_status


@pytest.mark.parametrize("raw, want", [
    ("disconnected", "disconnected"),
    ("connected_requesting", "awaiting_start"),
    ("connected_charging", "charging"),
    ("connected_finished", "paused"),
    ("Connected charging", "charging"),
    ("unknown", "unknown"),
])
def test_zaptec_charger_mode(raw, want):
    assert normalize_status(raw) == want


def test_connected_finished_startas_igen_av_motorn():
    # #1123: läget måste vara ett där motorn kallar turn_on igen när det är dags att ladda
    # (paused/awaiting_start/off). "completed" låser fast charge_completed och laddningen
    # startar aldrig om, även vid t.ex. 40 % SOC.
    assert normalize_status("connected_finished") in {"paused", "awaiting_start", "off"}
    assert normalize_status("connected_finished") != "completed"


def test_ocpp_ord_ror_sig_inte():
    assert normalize_status("connected") == "awaiting_start"
    assert normalize_status("Charging") == "charging"
