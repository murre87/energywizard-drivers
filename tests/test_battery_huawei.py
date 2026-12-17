"""Huawei LUNA2000-drivrutinen: håll via urladdningsgräns 0, tvång via tjänster,
återställning av gränser, entitetsuppslag när config saknar gränserna."""
import pytest

from drivers import host
from drivers.battery_huawei import HuaweiBatteryDriver


class FakeHA:
    def __init__(self, states=None, attrs=None, names=None):
        self.states = dict(states or {})
        self.attrs = attrs or {}
        self.names = names or {}
        self.calls = []
        self._states_cache = {}
    def _get_numeric_state(self, e):
        v = self.states.get(e)
        return None if v is None else float(v)
    def _get_raw_state(self, e):
        return self.states.get(e)
    def get_attribute(self, e, a):
        return self.attrs.get((e, a))
    def get_power_w(self, e):
        v = self.states.get(e)
        return None if v is None else float(v)
    def set_number(self, e, v, force=False):
        self.calls.append(("set_number", e, v))
        self.states[e] = v
        return True
    def call_service(self, dom, svc, data):
        self.calls.append(("service", dom, svc, data))
        return True
    def all_entity_names(self):
        return dict(self.names)


@pytest.fixture
def fake():
    def make(**kw):
        f = FakeHA(**kw)
        host.bind(homeassistant=f)
        return f
    yield make
    host.unbind()


ENTS = {"soc": "sensor.soc", "power": "sensor.p", "device_id": "hwbat",
        "max_discharge_power": "number.max_dis", "max_charge_power": "number.max_chg"}


def test_hold_satter_urladdningsgrans_noll_och_auto_aterstaller(fake):
    f = fake(states={"sensor.soc": 55, "sensor.p": 0, "number.max_dis": 5000, "number.max_chg": 5000})
    d = HuaweiBatteryDriver(entities=ENTS, max_power_w=5000)
    assert d.supported_intents() == {"auto", "charge", "discharge", "hold", "idle"}
    assert d.apply_intent("hold")
    assert f.states["number.max_dis"] == 0 and f.states["number.max_chg"] == 5000  # solen får ladda
    assert ("service", "huawei_solar", "stop_forcible_charge", {"device_id": "hwbat"}) in f.calls
    assert d.apply_intent("auto")
    assert f.states["number.max_dis"] == 5000                                     # återställd, inte kvar på 0


def test_idle_stanger_bada_och_laddning_aterstaller(fake):
    f = fake(states={"sensor.soc": 55, "sensor.p": 0, "number.max_dis": 4000, "number.max_chg": 3000})
    d = HuaweiBatteryDriver(entities=ENTS, max_power_w=5000)
    assert d.apply_intent("idle")
    assert f.states["number.max_dis"] == 0 and f.states["number.max_chg"] == 0
    assert d.apply_intent("charge", 2400)
    assert f.states["number.max_dis"] == 4000 and f.states["number.max_chg"] == 3000
    assert f.calls[-1] == ("service", "huawei_solar", "forcible_charge",
                           {"device_id": "hwbat", "power": 2400, "duration": 30})


def test_omstart_mitt_i_hall_aterstaller_till_entitetens_max(fake):
    f = fake(states={"sensor.soc": 55, "sensor.p": 0, "number.max_dis": 0, "number.max_chg": 5000},
             attrs={("number.max_dis", "max"): 5000})
    d = HuaweiBatteryDriver(entities=ENTS, max_power_w=5000)   # inget minne av värdet före håll
    assert d.apply_intent("discharge", 2000)
    assert f.states["number.max_dis"] == 5000
    assert f.calls[-1][2] == "forcible_discharge"


def test_utan_gransentiteter_inget_hall(fake):
    fake(states={"sensor.soc": 55, "sensor.p": 0}, names={})
    d = HuaweiBatteryDriver(entities={"soc": "sensor.soc", "power": "sensor.p", "device_id": "hwbat"})
    assert d.supported_intents() == {"auto", "charge", "discharge"}
    assert not d.apply_intent("hold")


def test_granser_hittas_i_ha_utan_config_och_device_ur_modes(fake):
    f = fake(states={"sensor.soc": 5, "sensor.p": 0,
                     "number.batteries_maximum_discharging_power": 5000,
                     "number.batteries_maximum_charging_power": 5000},
             names={"number.batteries_maximum_discharging_power": "Batteries Maximum discharging power",
                    "number.batteries_maximum_charging_power": "Batteries Maximum charging power"})
    modes = {"charge": {"service": "huawei_solar.forcible_charge",
                        "data": {"device_id": "hwbat", "duration": 30}, "power_field": "power"}}
    d = HuaweiBatteryDriver(entities={"soc": "sensor.soc", "power": "sensor.p"}, modes=modes)
    assert "hold" in d.supported_intents() and "idle" in d.supported_intents()
    assert d.apply_intent("hold")
    assert f.states["number.batteries_maximum_discharging_power"] == 0


def test_tva_gransentiteter_gissas_aldrig(fake):
    fake(states={"sensor.soc": 55, "sensor.p": 0},
         names={"number.a_maximum_discharging_power": "A Maximum discharging power",
                "number.b_maximum_discharging_power": "B Maximum discharging power"})
    d = HuaweiBatteryDriver(entities={"soc": "sensor.soc", "power": "sensor.p", "device_id": "hwbat"})
    assert "hold" not in d.supported_intents()


def test_refresh_skriver_om_tvangsommando(fake):
    f = fake(states={"sensor.soc": 55, "sensor.p": 0, "number.max_dis": 5000, "number.max_chg": 5000})
    d = HuaweiBatteryDriver(entities=ENTS, max_power_w=5000)
    assert d.apply_intent("charge", 2000, now=1000.0)
    assert not d.refresh(now=1500.0)
    assert d.refresh(now=1000.0 + 901)
    assert [c for c in f.calls if c[0] == "service"][-1][2] == "forcible_charge"
    assert d.apply_intent("hold", now=2000.0)
    assert not d.refresh(now=2000.0 + 5000)      # håll är bestående, ingen omskrivning
