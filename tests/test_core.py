import asyncio
from pathlib import Path
from unittest.mock import patch

from homeassistant import bootstrap, config_entries, core, loader
from homeassistant.helpers import device_registry as dr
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

        registry = er.async_get(hass)
        devices = dr.async_get(hass)
        # Reproduce the pre-0.2 registry with a user-customized tracker.
        legacy = registry.async_get_or_create(
            "device_tracker",
            DOMAIN,
            "legacy:tracker",
            suggested_object_id="phone",
            config_entry=entry,
        )
        registry.async_update_entity(legacy.entity_id, name="My phone")
        assert legacy.device_id is None
        with patch(
            "custom_components.zyxel_network_presence.config_flow.uuid4"
        ) as uuid:
            uuid.return_value.hex = "legacy"
            await change(
                {"next_step_id": "trackers"},
                {"item": row["mac"]},
                {"name": "Phone", "enabled": True, "mac": row["mac"], "mode": "and"},
            )
        assert hass.states.get("device_tracker.phone").state == "home"
        tracker = registry.async_get("device_tracker.phone")
        assert tracker is not None and tracker.unique_id
        assert tracker.config_entry_id == entry.entry_id
        assert tracker.device_id is not None

        def entities_for(device_id):
            return [
                e
                for e in er.async_entries_for_config_entry(registry, entry.entry_id)
                if e.device_id == device_id
            ]

        assert len(entities_for(tracker.device_id)) == 7
        assert tracker.name == "My phone"
        assert tracker.entity_category is None
        assert (
            dr.CONNECTION_NETWORK_MAC,
            dr.format_mac(row["mac"]),
        ) in devices.async_get(tracker.device_id).connections
        assert hass.states.get("sensor.phone_ip_address").state == row["ip"]
        assert hass.states.get("sensor.phone_access_point").state == "Test"
        assert hass.states.get("sensor.phone_hostname").state == "unknown"
        assert hass.states.get("sensor.phone_mac_address").state == row["mac"]
        assert hass.states.get("sensor.phone_ssid").state == "Home"
        ap_device = devices.async_get(
            registry.async_get("sensor.test_devices").device_id
        )
        assert (DOMAIN, entry.options["aps"][0]["id"]) in ap_device.identifiers
        assert ap_device.configuration_url == "https://192.0.2.1"
        assert len(entities_for(ap_device.id)) == 5
        assert len(dr.async_entries_for_config_entry(devices, entry.entry_id)) == 2
        await hass.async_block_till_done()
        await change(
            {"next_step_id": "groups"},
            {"item": "new"},
            {"name": "Family", "enabled": True, "action": "include:-1"},
            {"mode": "and", "ssid": "Home", "ap": "*"},
            {"name": "Family", "enabled": True, "action": "save"},
        )
        assert hass.states.get("sensor.family_count").state == "1"
        assert (
            len(entities_for(registry.async_get("sensor.family_count").device_id)) == 2
        )
        restored = registry.async_get("device_tracker.phone")
        assert restored.unique_id == tracker.unique_id
        assert restored.name == "My phone"
        await change(
            {"next_step_id": "trackers"},
            {"item": "new"},
            {"name": "Offline", "enabled": True, "ip": "192.0.2.99", "mode": "and"},
        )
        offline = registry.async_get("device_tracker.offline_presence")
        assert offline.unique_id and offline.unique_id != tracker.unique_id
        assert hass.states.get("device_tracker.offline_presence").state == "not_home"
        await change(
            {"next_step_id": "trackers"},
            {"item": "new"},
            {"name": "Everyone", "enabled": True, "ssid": "Home", "mode": "and"},
        )
        assert (
            registry.async_get("sensor.everyone_ip_address").device_id
            != tracker.device_id
        )
        assert hass.states.get("sensor.everyone_ip_address").state == row["ip"]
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
        count = hass.states.get("sensor.family_count")
        assert count.state == "unavailable"
        assert count.attributes["devices"][0]["mac"] == row["mac"]
        assert hass.states.get("binary_sensor.family_presence").state == "on"
        assert not events
        network.clients["second"].read.side_effect = None
        network.clients["second"].read.return_value = [
            dict(row, mac="12:34:56:78:90:BC", ip="192.0.2.6")
        ]
        await network.async_refresh()
        await network.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get("sensor.everyone_ip_address").state == "unknown"
        assert hass.states.get("sensor.everyone_mac_address").state == "unknown"
        assert hass.states.get("sensor.everyone_ssid").state == "Home"
        assert hass.states.get("device_tracker.everyone_presence").state == "home"
        assert len(events) == 1
        assert hass.states.get("sensor.family_count").state == "2"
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
            assert hass.states.get("sensor.phone_ip_address").state == (
                row["ip"] if enabled else "unavailable"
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
        # On reload without matches, restore only persistent details.
        seen = hass.states.get("sensor.phone_last_seen").state
        with patch(
            "custom_components.zyxel_network_presence.Client.read", return_value=[]
        ):
            await ce.async_reload(entry.entry_id)
            await hass.async_block_till_done()
            assert hass.states.get("device_tracker.phone").state == "not_home"
            assert hass.states.get("sensor.phone_ip_address").state == row["ip"]
            assert hass.states.get("sensor.phone_last_seen").state == seen
            assert hass.states.get("sensor.phone_access_point").state == "unknown"
            assert hass.states.get("sensor.phone_ssid").state == "unknown"

        await change(
            {"next_step_id": "trackers"},
            {"item": "new"},
            {
                "name": "Second",
                "enabled": True,
                "mac": row["mac"],
                "ssid": "Home",
                "mode": "and",
            },
        )
        assert len(entities_for(tracker.device_id)) == 14
        second = entry.options["trackers"][-1]["id"]
        assert (
            "Second"
            in registry.async_get(
                registry.async_get_entity_id("sensor", DOMAIN, second + ":ip")
            ).original_name
        )
        await change(
            {"next_step_id": "trackers"},
            {"item": second},
            {"next_step_id": "edit"},
            {
                "name": "Second",
                "enabled": True,
                "mac": "12:34:56:78:90:CE",
                "mode": "and",
            },
        )
        assert len(entities_for(tracker.device_id)) == 7
        new_device = registry.async_get(
            registry.async_get_entity_id("sensor", DOMAIN, second + ":ip")
        ).device_id
        assert new_device and new_device != tracker.device_id
        await change(
            {"next_step_id": "trackers"},
            {"item": second},
            {"next_step_id": "delete"},
            {},
        )
        assert devices.async_get(new_device) is None
        assert len(entities_for(tracker.device_id)) == 7
        # Simulate another integration owning a device before Zyxel sees it.
        foreign = config_entries.ConfigEntry(
            version=1,
            minor_version=1,
            domain="esphome",
            title="Existing",
            data={},
            options={},
            source="user",
            unique_id="existing",
            discovery_keys={},
            subentries_data=(),
        )
        with patch.object(ce, "async_setup", return_value=True):
            await ce.async_add(foreign)
        shared_mac = "12:34:56:78:90:DD"
        existing = devices.async_get_or_create(
            config_entry_id=foreign.entry_id,
            connections={(dr.CONNECTION_NETWORK_MAC, shared_mac)},
            name="Existing",
        )
        await change(
            {"next_step_id": "trackers"},
            {"item": "new"},
            {"name": "ESP", "enabled": True, "mac": shared_mac, "mode": "and"},
        )
        if hasattr(devices, "async_get_device_by_connection"):
            own = devices.async_get_device_by_connection(
                (dr.CONNECTION_NETWORK_MAC, shared_mac), entry.entry_id
            )
            assert own.id != existing.id
            assert len(entities_for(own.id)) == 7
            assert not entities_for(existing.id)
        else:
            assert len(entities_for(existing.id)) == 7
        assert devices.async_get(existing.id).name == "Existing"
        await change(
            {"next_step_id": "trackers"},
            {"item": entry.options["trackers"][-1]["id"]},
            {"next_step_id": "delete"},
            {},
        )
        if hasattr(devices, "async_get_device_by_connection"):
            assert devices.async_get(existing.id).config_entry_id == foreign.entry_id
            assert devices.async_get(own.id) is None
        else:
            assert devices.async_get(existing.id).config_entries == {foreign.entry_id}
        assert not entities_for(existing.id)
        await ce.async_unload(entry.entry_id)
        await hass.async_stop(force=True)
