"""EnergyWizard #1115: Zaptec Go via custom-components/zaptec v0.8.x. Sensorn "Charger mode" ger connected_*,
som måste bli samma ord som motorn använder, annars ser den aldrig awaiting_start eller charging."""
import pytest

from drivers.charger_generic import normalize_status


@pytest.mark.parametrize("raw, want", [
    ("disconnected", "disconnected"),
    ("connected_requesting", "awaiting_start"),
    ("connected_charging", "charging"),
    ("connected_finished", "completed"),
    ("Connected charging", "charging"),
    ("unknown", "unknown"),
])
def test_zaptec_charger_mode(raw, want):
    assert normalize_status(raw) == want


def test_ocpp_ord_ror_sig_inte():
    assert normalize_status("connected") == "awaiting_start"
    assert normalize_status("Charging") == "charging"
