"""energywizard #927: drivrutiner rapporterar växelriktarens egen min-SoC
som min_soc_pct när den faktiskt går att läsa; annars okänd (None)."""
from drivers import ftw_device
from drivers.battery_generic import GenericBatteryDriver
from drivers.battery_ferroamp import FerroampBatteryDriver


def _ftw(battery):
    drv = ftw_device.FtwBatteryDriver.__new__(ftw_device.FtwBatteryDriver)
    drv.capacity_kwh = 10.0
    drv._name = "saj"

    class Dev:
        emits = {"battery": battery}

        def fresh(self, kind=None, max_age=120):
            return True
    drv._dev = Dev()
    return drv


def test_ftw_min_soc_pct_passthrough():
    assert _ftw({"soc": 50, "min_soc_pct": 15}).read_state()["min_soc_pct"] == 15
    assert _ftw({"soc": 50, "soc_min_pct": 10}).read_state()["min_soc_pct"] == 10
    assert _ftw({"soc": 50}).read_state()["min_soc_pct"] is None


def test_generic_min_soc_entity():
    from drivers import host
    values = {"sensor.soc": 50.0, "number.min_soc": 15.0, "sensor.power": 0.0}

    class FakeHA:
        _states_cache = {}
        def _get_numeric_state(self, e):
            return values.get(e)
        def get_power_w(self, e):
            return values.get(e)
        def _get_raw_state(self, e):
            return None
    host.bind(homeassistant=FakeHA())
    drv = GenericBatteryDriver(entities={"soc": "sensor.soc", "power": "sensor.power",
                                         "min_soc": "number.min_soc"})
    assert drv.read_state()["min_soc_pct"] == 15.0
    drv = GenericBatteryDriver(entities={"soc": "sensor.soc", "power": "sensor.power"})
    assert drv.read_state()["min_soc_pct"] is None
    host.unbind()


def test_ferroamp_standby_stops_at_effective_reserve():
    d = FerroampBatteryDriver(reserve_soc=0, max_soc=100, normal_max_soc=90,
                              discharge_buffer_soc=0)
    d.configure_limits(90, 15, reserve_soc=15)  # enhetens golv 15 över reserv 0
    assert not d._soc_allows('standby', 15)
    assert d._soc_allows('standby', 20)
    assert not d._soc_allows('discharge', 15)
