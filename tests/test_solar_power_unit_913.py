"""#913: soldrivrutinerna läser pv-effekt enhetsmedvetet via värdens get_power_w
(kW räknas om, energigivare i kWh avvisas i Core), inte som rått tal."""
import pytest

from drivers import host, solar_generic, solar_huawei, solar_modbus_register


class FakeHA:
    def __init__(self, power=None, numeric=None):
        self.power = power or {}
        self.numeric = numeric or {}
        self.power_calls = []

    def get_power_w(self, e):
        self.power_calls.append(e)
        return self.power.get(e)

    def _get_numeric_state(self, e):
        return self.numeric.get(e)

    def _get_raw_state(self, e):
        return None


@pytest.fixture
def fake():
    def make(**kw):
        f = FakeHA(**kw)
        host.bind(homeassistant=f)
        return f
    yield make
    host.unbind()


def test_generisk_laser_pv_enhetsmedvetet(fake):
    f = fake(power={"sensor.sol_effekt": 3200.0},
             numeric={"sensor.sol_effekt": 3.2, "sensor.sol_idag": 18.5})
    drv = solar_generic.GenericNumberSolarDriver(
        {"pv_power_w": "sensor.sol_effekt", "today_kwh": "sensor.sol_idag"})
    out = drv.read_production()
    assert out["pv_power_w"] == 3200.0          # get_power_w, inte råa 3.2
    assert out["today_kwh"] == 18.5
    assert f.power_calls == ["sensor.sol_effekt"]


def test_generisk_energigivare_blir_none_inte_watt(fake):
    # Core:s get_power_w avvisar kWh-givare med None; drivrutinen ska inte
    # falla tillbaka på det råa talet.
    fake(power={"sensor.sol_energi": None}, numeric={"sensor.sol_energi": 8500.0})
    drv = solar_generic.GenericNumberSolarDriver({"pv_power_w": "sensor.sol_energi"})
    assert drv.read_production()["pv_power_w"] is None


def test_huawei_och_modbus_laser_pv_enhetsmedvetet(fake):
    f = fake(power={"sensor.pv": 4100.0}, numeric={"sensor.pv": 4.1})
    assert solar_huawei.HuaweiSolarServiceDriver(
        {"pv_power_w": "sensor.pv"}).read_production()["pv_power_w"] == 4100.0
    assert solar_modbus_register.ModbusRegisterSolarDriver(
        {"pv_power_w": "sensor.pv"}).read_production()["pv_power_w"] == 4100.0
    assert f.power_calls == ["sensor.pv", "sensor.pv"]
