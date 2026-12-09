"""#660 (energywizard): en Thermia-skrivning som inte når pumpen (nätverk, inget svar) är drift (⚠️), inte ett
programfel (❌). Bara pumpens eget felsvar blir ❌, och då med Modbus-felkoden så att orsaken syns i telemetrin."""
from unittest.mock import MagicMock

import pytest

from drivers import host


class _NoShadow:
    active = staticmethod(lambda: False)
    record = staticmethod(lambda what, detail="": None)


@pytest.fixture
def pump(monkeypatch):
    host.bind(shadow=_NoShadow)
    from drivers import thermia_pump
    monkeypatch.setattr(thermia_pump, "PUMP_IPS", ["192.0.2.10"])
    monkeypatch.setattr(thermia_pump, "_write_value_ok", lambda reg, value: True)
    monkeypatch.setattr(thermia_pump.time, "sleep", lambda s: None)
    yield thermia_pump
    host.unbind()


def _client(result=None, exc=None):
    c = MagicMock()
    if exc is not None:
        c.write_register.side_effect = exc
    else:
        c.write_register.return_value = result
    return c


def test_ingen_anslutning_ar_drift(pump, monkeypatch, capsys):
    monkeypatch.setattr(pump, "_get_client", lambda: None)
    assert pump._write_holding(13, 600) is False
    out = capsys.readouterr().out
    assert "❌" not in out and "svarade inte" in out


def test_natverksfel_ar_drift(pump, monkeypatch, capsys):
    monkeypatch.setattr(pump, "_get_client", lambda: _client(exc=OSError("Connection reset")))
    assert pump._write_holding(13, 600) is False
    out = capsys.readouterr().out
    assert "❌" not in out and "Nätverksfel" in out


def test_inget_svar_ar_drift(pump, monkeypatch, capsys):
    monkeypatch.setattr(pump, "_get_client", lambda: _client(result=None))
    assert pump._write_holding(13, 600) is False
    assert "❌" not in capsys.readouterr().out


def test_pumpens_felsvar_ar_fel_med_felkod(pump, monkeypatch, capsys):
    res = MagicMock()
    res.isError.return_value = True
    res.exception_code = 3
    monkeypatch.setattr(pump, "_get_client", lambda: _client(result=res))
    assert pump._write_holding(13, 600) is False
    out = capsys.readouterr().out
    assert "❌ Husdata: Värmepumpen avvisade skrivningen av 600 till register 13" in out
    assert "Modbus-undantag 3: otillåtet värde" in out


def test_lyckad_skrivning(pump, monkeypatch):
    ok = MagicMock()
    ok.isError.return_value = False
    monkeypatch.setattr(pump, "_get_client", lambda: _client(result=ok))
    assert pump._write_holding(13, 600) is True
def _error_res(code):
    res = MagicMock()
    res.isError.return_value = True
    res.exception_code = code
    return res


def _sequence_client(pump, monkeypatch, outcomes):
    """outcomes: lista av svar/undantag per försök. Returnerar anropslistan."""
    calls = []

    def make():
        outcome = outcomes[min(len(calls), len(outcomes) - 1)]
        calls.append(outcome)
        if isinstance(outcome, Exception):
            return _client(exc=outcome)
        return _client(result=outcome)

    monkeypatch.setattr(pump, "_get_client", make)
    return calls


def test_connect_exception_ar_drift_inte_krasch(pump, monkeypatch, capsys):
    """pymodbus connect() kan kasta i stället för False: ⚠️, inte propagera (#660)."""
    class Boom:
        def __init__(self, *a, **kw):
            pass

        def connect(self):
            raise ConnectionError("gateway borta")

        def close(self):
            raise OSError("redan stängd")

    monkeypatch.setattr(pump, "ModbusTcpClient", Boom)
    assert pump._write_holding(13, 600) is False
    out = capsys.readouterr().out
    assert "⚠️" in out and "❌" not in out


def test_definitiv_avvisning_utan_retry(pump, monkeypatch, capsys):
    calls = _sequence_client(pump, monkeypatch, [_error_res(3)])  # otillåtet värde
    assert pump._write_holding(13, 600) is False
    assert len(calls) == 1  # samma svar varje försök – ingen retry-spam
    out = capsys.readouterr().out
    assert "❌ Husdata: Värmepumpen avvisade" in out


def test_upptagen_pump_ar_transient(pump, monkeypatch, capsys):
    calls = _sequence_client(pump, monkeypatch, [_error_res(6)])  # upptagen
    assert pump._write_holding(13, 600) is False
    assert len(calls) == 3
    out = capsys.readouterr().out
    assert "⚠️" in out and "❌" not in out


def test_avvisning_sedan_natverksfel_klassas_efter_sista_forsoket(pump, monkeypatch, capsys):
    calls = _sequence_client(
        pump, monkeypatch, [_error_res(4), OSError("x"), OSError("x")]
    )
    assert pump._write_holding(13, 600) is False
    assert len(calls) == 3
    out = capsys.readouterr().out
    assert "⚠️ Husdata: Kunde inte skriva" in out and "❌" not in out
