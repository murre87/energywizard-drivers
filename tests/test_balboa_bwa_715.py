"""#715: Balboa via BWA (water_heater) styrs från Home Assistant.

Flyttad hit från core-PR #1006: drivrutinerna är vendored i core och ändras
här, taggas, och synkas med scripts/sync_drivers.py --bump.
"""
from contextlib import contextmanager
from unittest.mock import MagicMock

from drivers import host
from drivers.spa_balboa import BalboaSpaDriver


@contextmanager
def fake_ha():
    ha = MagicMock()
    host.bind(homeassistant=ha)
    try:
        yield ha
    finally:
        host.unbind()


def test_water_heater_satter_temperatur_och_laser_electric_som_varme():
    with fake_ha() as ha:
        ha._get_numeric_attribute.side_effect = [37.0, 38.0]
        ha._get_raw_state.side_effect = ["electric", "high"]
        ha.get_attribute.return_value = None
        state = BalboaSpaDriver({
            "water_heater": "water_heater.bwa_spa",
            "range_select": "select.bwa_spa_temperature_range",
        }).read_state()
        assert state["current_temp"] == 37.0 and state["target_temp"] == 38.0
        assert state["heater_state"] == "heating"
        assert state["economy_mode"] == 0.0
        ha.get_attribute.return_value = ["high", "low"]
        BalboaSpaDriver({
            "water_heater": "water_heater.bwa_spa",
            "range_select": "select.bwa_spa_temperature_range",
        }).set_target_temp(36.5)
    ha.call_service.assert_called_once_with(
        "water_heater", "set_temperature",
        {"entity_id": "water_heater.bwa_spa", "temperature": 36.5})


def test_fahrenheit_raknas_om_till_celsius():
    with fake_ha() as ha:
        ha._get_raw_state.return_value = "fahrenheit"
        ha._get_numeric_attribute.side_effect = [98.6, 104.0]
        state = BalboaSpaDriver({
            "water_heater": "water_heater.bwa_spa",
            "temp_scale": "select.bwa_spa_temperature_scale",
        }).read_state()
        assert state["current_temp"] == 37.0 and state["target_temp"] == 40.0
        BalboaSpaDriver({
            "water_heater": "water_heater.bwa_spa",
            "temp_scale": "select.bwa_spa_temperature_scale",
        }).set_target_temp(38.0)
    ha.call_service.assert_called_once_with(
        "water_heater", "set_temperature",
        {"entity_id": "water_heater.bwa_spa", "temperature": 100.4})


def test_off_ar_inte_fahrenheit():
    """Enhetsattributet 'off' innehåller f men är ingen Fahrenheit-enhet."""
    with fake_ha() as ha:
        ha._get_numeric_attribute.side_effect = [10.0, 10.0]
        ha._get_raw_state.return_value = "heat"
        ha.get_attribute.return_value = "off"
        state = BalboaSpaDriver({"current_temp": "climate.bp6013g1"}).read_state()
        assert state["current_temp"] == 10.0 and state["target_temp"] == 10.0
