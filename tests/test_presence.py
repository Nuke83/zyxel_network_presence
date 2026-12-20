import pytest

from custom_components.zyxel_network_presence.client import Client, Failure, parse
from custom_components.zyxel_network_presence.model import evaluate, match, select

ROW = {
    "mac": "12:34:56:78:90:AB",
    "ip": "192.0.2.10",
    "ssid": "Home",
    "ap": "a",
    "rssi": -40,
}


@pytest.mark.parametrize(
    "spec,expected",
    [
        ({"ip": "192.0.2.10-192.0.2.20"}, True),
        ({"ip": "192.0.2.1-192.0.2.10"}, True),
        ({"ip": "192.0.2.0/24", "ssid": "Guests"}, False),
        ({"ip": "192.0.2.0/24", "mac": "12:34:*:*:*:*"}, True),
        ({"ip": "192.0.2.11", "mac": "12:34:*:*:*:*", "mode": "or"}, True),
    ],
)
def test_rules(spec, expected):
    assert match(spec, ROW) is expected


@pytest.mark.parametrize(
    "mode,mac,result",
    [
        ("and", ROW["mac"], None),
        ("and", "00:11:22:33:44:55", False),
        ("or", ROW["mac"], True),
        ("or", "00:11:22:33:44:55", None),
    ],
)
def test_missing_ip(mode, mac, result):
    assert (
        match({"mode": mode, "mac": mac, "ip": "192.0.2.1"}, dict(ROW, ip=None))
        is result
    )


def test_roaming():
    b = dict(ROW, ap="b")
    assert list(select([ROW, b], {}).values()) == [ROW]
    assert list(select([ROW, b], select([b], {})).values()) == [b]
    assert (
        next(iter(select([ROW, dict(b, rssi=None)], select([b], {})).values()))["ap"]
        == "b"
    )
    assert next(iter(select([ROW, dict(b, rssi=-20)], {}).values()))["ap"] == "b"


def test_group():
    def check(inc, exc=None, failed=None, active=None, rows=None):
        if rows is None:
            rows = [ROW]
        if active is None:
            active = {"a", "b"}
        if failed is None:
            failed = {"b"}
        if exc is None:
            exc = []
        return evaluate(
            {"enabled": True, "include": inc, "exclude": exc},
            select(rows, {}),
            active,
            failed,
        )

    assert check([]) == ("home", "unavailable", [ROW])
    assert check([{"ap": "a"}]) == ("home", 1, [ROW])
    assert check([{"ap": "b"}]) == ("unavailable", "unavailable", [])
    assert check([{"ap": "b"}], active={"a"})[0] == "unavailable"
    assert check([], active=set())[0] == "unavailable"
    assert check([{"ap": "a"}, {"ssid": "Home"}], [{"mac": ROW["mac"]}], set()) == (
        "not_home",
        0,
        [],
    )
    assert check([], [], set(), rows=[]) == ("not_home", 0, [])
    missing = dict(ROW, ip=None, mac="12:34:56:78:90:CC")
    assert check([{"ip": "192.0.2.10"}], [], set(), rows=[ROW, missing]) == (
        "home",
        "unknown",
        [ROW],
    )
    assert check([], [{"ip": "192.0.2.10"}], set(), rows=[missing]) == (
        "unknown",
        "unknown",
        [],
    )


def test_station_format():
    assert parse("var zyshdata0=[{'_index':[]}];") == []
    row = {
        "_MAC": ROW["mac"],
        "_SSID": "Sam's WLAN",
        "_IPv4": "0.0.0.0",
        "_RSSI_dBm": "-54 dBm",
    }
    data = parse("var zyshdata0=[{'_index':[" + repr(row) + "]}];")
    assert data[0]["ip"] is None and data[0]["rssi"] == -54
    for s in (
        "",
        "<html>",
        "var zyshdata0=[{}];",
        "var zyshdata0=[{'_index':[evil()]}];",
    ):
        with pytest.raises(Failure):
            parse(s)


def test_expired_session(monkeypatch):
    from types import SimpleNamespace

    client = Client({"host": "example.test", "verify": True})
    client.logged = True
    answers = iter([401, 200])
    logins = []
    monkeypatch.setattr(client, "login", lambda: logins.append(1))
    monkeypatch.setattr(
        client,
        "request",
        lambda *args: SimpleNamespace(
            status_code=next(answers),
            is_redirect=False,
            text="var zyshdata0=[{'_index':[]}];",
        ),
    )
    assert client.read() == []
    assert len(logins) == 1


@pytest.mark.parametrize(
    "rule,expected",
    [
        ({"mac": ROW["mac"]}, True),
        ({"mac": ROW["mac"], "ip": ROW["ip"], "mode": "and"}, True),
        ({"mac": ROW["mac"], "ssid": "Home"}, True),
        ({"mac": ROW["mac"], "ip": ROW["ip"], "mode": "or"}, False),
        ({"ip": ROW["ip"]}, False),
        ({"ssid": "Home"}, False),
        ({"mac": "12:34:*:*:*:*"}, False),
    ],
)
def test_registry_identity(rule, expected):
    from custom_components.zyxel_network_presence.devices import required_mac

    assert required_mac({"include": [rule]}) == (ROW["mac"] if expected else None)


def test_common_values():
    from custom_components.zyxel_network_presence.model import common_values

    a = dict(ROW, last_seen="2026-02-02T00:00:00+00:00")
    b = dict(a, ip=None, mac="12:34:56:78:90:BC", last_seen="2026-02-02T00:00:01+00:00")
    for rows in ([a, b], [b, a]):
        result = common_values(rows)
        assert result["mac"] is result["ip"] is None
        assert result["ssid"] == "Home"
        assert result["last_seen"] == b["last_seen"]


def test_metadata(monkeypatch):
    from types import SimpleNamespace

    client = Client({"host": "example.test"})
    responses = iter(
        [
            "{'_serial_number':'AB1234'}",
            "{'_Model_Name':'NWA50AX Pro','_Firmware_Version':'V7.12(1)'}",
            "{'_MAC':'12-34-56-78-90-AB'}",
        ]
    )
    monkeypatch.setattr(
        client,
        "request",
        lambda *args: SimpleNamespace(status_code=200, text=next(responses)),
    )
    assert client.device_metadata() == {
        "serial_number": "AB1234",
        "model": "NWA50AX Pro",
        "sw_version": "V7.12(1)",
        "mac": ROW["mac"],
    }

    def fail(*args):
        raise Failure("cannot_connect")

    monkeypatch.setattr(client, "request", fail)
    assert client.device_metadata() == {}
