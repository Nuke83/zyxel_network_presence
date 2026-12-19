import asyncio
from pathlib import Path
from unittest.mock import patch

from homeassistant import bootstrap, config_entries, core, loader
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.config_validation import custom_serializer

try:
    from probatio import to_field_list as convert
except ImportError:  # Core 2026.2
    from voluptuous_serialize import convert

from custom_components.zyxel_network_presence import DOMAIN


def test_install(tmp_path):
    (tmp_path / "custom_components").symlink_to(Path("custom_components").resolve())
    asyncio.run(asyncio.wait_for(run(tmp_path), 20))


async def run(path):
    hass = core.HomeAssistant(str(path))
    hass.config.skip_pip = True
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    await loader.async_get_custom_components(hass)
    await bootstrap.async_load_base_functionality(hass)
    ce = hass.config_entries
    hass.state = core.CoreState.running
    row = {"mac": "12:34:56:78:90:AB", "ssid": "Home", "ip": "192.0.2.5", "rssi": -45}
    with (
        patch(
            "custom_components.zyxel_network_presence.config_flow.probe",
            return_value={"address": "192.0.2.1", "hardware": "abc"},
        ),
        patch(
            "custom_components.zyxel_network_presence.Client.read", return_value=[row]
        ),
    ):
        start = await ce.flow.async_init(DOMAIN, context={"source": "user"})
        convert(start["data_schema"], custom_serializer=custom_serializer)
        done = await ce.flow.async_configure(
            start["flow_id"],
            {
                "name": "Test",
                "host": "192.0.2.1",
                "username": "test",
                "password": "test",
                "verify": True,
                "enabled": True,
            },
        )
        await hass.async_block_till_done()
        entry = done["result"]
        assert entry.state.value == "loaded"
        assert len(hass.states.async_all()) >= 5

        async def change(*steps):
            f = await ce.options.async_init(entry.entry_id)
            for data in steps:
                if f.get("data_schema") is not None:
                    convert(f["data_schema"], custom_serializer=custom_serializer)
                f = await ce.options.async_configure(f["flow_id"], data)
            assert f["type"] == "create_entry", f
            await hass.async_block_till_done()

        await change(
            {"next_step_id": "trackers"},
            {"item": row["mac"]},
            {"name": "Phone", "enabled": True, "mac": row["mac"], "mode": "and"},
        )
        assert hass.states.get("device_tracker.phone").state == "home"
        registry = er.async_get(hass)
        tracker = registry.async_get("device_tracker.phone")
        assert tracker is not None and tracker.unique_id
        assert tracker.config_entry_id == entry.entry_id
        registry.async_update_entity("device_tracker.phone", name="My phone")
        await hass.async_block_till_done()
        await change(
            {"next_step_id": "groups"},
            {"item": "new"},
            {"name": "Family", "enabled": True, "action": "include:-1"},
            {"mode": "and", "ssid": "Home", "ap": "*"},
            {"name": "Family", "enabled": True, "action": "save"},
        )
        assert hass.states.get("sensor.family_anzahl").state == "1"
        restored = registry.async_get("device_tracker.phone")
        assert restored.unique_id == tracker.unique_id
        assert restored.name == "My phone"
        await change(
            {"next_step_id": "trackers"},
            {"item": "new"},
            {"name": "Offline", "enabled": True, "ip": "192.0.2.99", "mode": "and"},
        )
        offline = registry.async_get("device_tracker.offline")
        assert offline.unique_id and offline.unique_id != tracker.unique_id
        assert hass.states.get("device_tracker.offline").state == "not_home"
        await change({"next_step_id": "settings"}, {"interval": 20, "events": True})
        network = entry.runtime_data
        assert network.update_interval.total_seconds() == 20
        from unittest.mock import Mock

        from custom_components.zyxel_network_presence.client import Failure

        events = []

        @core.callback
        def capture(event):
            events.append(event.data)

        hass.bus.async_listen(DOMAIN + "_new_device", capture)
        network.clients["second"] = Mock(ap={"name": "Other"})
        network.clients["second"].read.return_value = [row]
        await network.async_refresh()
        network.clients["second"].read.side_effect = Failure("cannot_connect")
        await network.async_refresh()
        count = hass.states.get("sensor.family_anzahl")
        assert count.state == "unavailable"
        assert count.attributes["devices"][0]["mac"] == row["mac"]
        assert hass.states.get("binary_sensor.family_anwesenheit").state == "on"
        assert not events
        network.clients["second"].read.side_effect = None
        network.clients["second"].read.return_value = [
            dict(row, mac="12:34:56:78:90:BC")
        ]
        await network.async_refresh()
        await network.async_refresh()
        await hass.async_block_till_done()
        assert len(events) == 1
        assert hass.states.get("sensor.family_anzahl").state == "2"
        ap = entry.options["aps"][0]
        for enabled in [False, True]:
            await change(
                {"next_step_id": "aps"},
                {"item": ap["id"]},
                {"next_step_id": "edit"},
                {
                    "name": "Renamed",
                    "host": ap["host"],
                    "username": ap["username"],
                    "verify": True,
                    "enabled": enabled,
                },
            )
            assert hass.states.get("device_tracker.phone").state == (
                "home" if enabled else "unavailable"
            )
        n = entry.runtime_data
        denied = Mock(side_effect=Failure("invalid_auth"))
        n.clients[ap["id"]].read = denied
        await n.async_refresh()
        await n.async_refresh()
        await hass.async_block_till_done()
        denied.assert_called_once()
        assert hass.states.get("device_tracker.phone").state == "unavailable"
        flow = next(
            f for f in ce.flow.async_progress() if f["context"]["source"] == "reauth"
        )
        response = await ce.flow.async_configure(
            flow["flow_id"], {"username": "test", "password": "changed"}
        )
        assert response["reason"] == "reauth_successful"
        await hass.async_block_till_done()
        assert hass.states.get("device_tracker.phone").state == "home"
        await ce.async_unload(entry.entry_id)
        await hass.async_stop(force=True)
