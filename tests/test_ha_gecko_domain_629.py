"""Regressionstester för ha_gecko domänhärledning (energywizard #629)."""
import types

from drivers import ha_gecko, host


def test_toggle_plug_and_set_economy_use_entity_domain():
    calls = []
    fake_ha = types.SimpleNamespace(
        post_service=lambda svc, payload, timeout=5: calls.append((svc, payload)),
        report_failure=lambda msg, err: (_ for _ in ()).throw(AssertionError(msg)),
    )
    prev = host._bound.get("homeassistant")
    host.bind(homeassistant=fake_ha)
    try:
        assert ha_gecko.toggle_plug(True, "switch.spa_plug") is True
        assert ha_gecko.toggle_plug(False, "input_boolean.spa_power") is True
        assert ha_gecko.toggle_plug(True, "light.spa_relay") is True
        assert ha_gecko.set_economy(True, "input_boolean.spa_eco") is True
        assert ha_gecko.toggle_plug(True, "unknown_domain.foo") is True
    finally:
        if prev is not None:
            host.bind(homeassistant=prev)
        else:
            host._bound.pop("homeassistant", None)

    assert calls == [
        ("switch/turn_on", {"entity_id": "switch.spa_plug"}),
        ("input_boolean/turn_off", {"entity_id": "input_boolean.spa_power"}),
        ("light/turn_on", {"entity_id": "light.spa_relay"}),
        ("input_boolean/turn_on", {"entity_id": "input_boolean.spa_eco"}),
        ("switch/turn_on", {"entity_id": "unknown_domain.foo"}),
    ]
