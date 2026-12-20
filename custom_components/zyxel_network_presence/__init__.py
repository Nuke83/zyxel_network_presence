"""Zyxel Network Presence."""

import asyncio
import logging
from datetime import timedelta
from time import monotonic

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt

from .client import Client, Failure
from .devices import DOMAIN, device_infos
from .model import common_values, evaluate, select

PLATFORMS = ["device_tracker", "sensor", "binary_sensor"]


class Network(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        self.cfg = entry.options
        super().__init__(
            hass,
            logging.getLogger(__name__),
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=self.cfg["interval"]),
        )
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True)
        self.clients = {a["id"]: Client(a) for a in self.cfg["aps"] if a["enabled"]}
        self.infos, self.shared = device_infos(self.cfg)
        self.details = {}
        self.metadata_pending = set(self.clients)
        self.stations = {}
        self.diag = {}
        self.lock = asyncio.Lock()

    async def start(self):
        self.memory = await self.store.async_load() or {
            "known": [],
            "initialized": [],
            "paused": [],
            "seen": {},
            "success": {},
        }
        # Older stores only have timestamps. Drop removed or retargeted trackers.
        history = self.memory.setdefault("history", {})
        trackers = {t["id"]: t["include"] for t in self.cfg["trackers"]}
        for key in list(history):
            if history[key]["rules"] != trackers.get(key):
                del history[key]
                self.memory["seen"].pop(key, None)
        self.memory["seen"] = {
            k: v for k, v in self.memory["seen"].items() if k in trackers
        }
        await self.async_config_entry_first_refresh()

    async def poll(self, key, client):
        mem = self.memory
        diag = self.diag[key] = {
            "success": dt.parse_datetime(mem["success"][key])
            if key in mem["success"]
            else None,
            "error": None,
            "duration": None,
            "count": None,
        }
        if key in mem["paused"]:
            diag["error"] = "invalid_auth"
            if not self.data:
                self.config_entry.async_start_reauth(self.hass, data={"ap": key})
            return []
        start = monotonic()
        try:
            rows = await self.hass.async_add_executor_job(client.read)
        except Failure as err:
            diag["error"] = str(err)
            if str(err) == "invalid_auth":
                mem["paused"].append(key)
                self.config_entry.async_start_reauth(self.hass, data={"ap": key})
            return []
        finally:
            diag["duration"] = round((monotonic() - start) * 1000)
        diag["success"] = dt.utcnow()
        if key in self.metadata_pending and client.logged:
            self.metadata_pending.remove(key)
            metadata = await self.hass.async_add_executor_job(client.device_metadata)
            info = self.infos[key]
            if address := metadata.pop("mac", None):
                info["connections"] = {(dr.CONNECTION_NETWORK_MAC, address)}
            info.update(metadata)
            if self.data is not None:
                # The AP was offline during setup and already has a registry entry.
                dr.async_get(self.hass).async_get_or_create(
                    config_entry_id=self.config_entry.entry_id, **info
                )
        mem["success"][key] = diag["success"].isoformat()
        diag["count"] = len({r["mac"] for r in rows})
        return [
            dict(
                r, ap=key, access_point=client.ap["name"], last_seen=mem["success"][key]
            )
            for r in rows
        ]

    @property
    def failed(self):
        return {key for key, v in self.diag.items() if v["error"]}

    def update_details(self, tracker, result):
        key = tracker["id"]
        status, _, hits = result
        history = self.memory["history"]
        if hits:
            values = common_values(hits)
            self.memory["seen"][key] = values["last_seen"]
            previous = history.get(key, {}).get("values", {})
            # Never combine a new station with the previous station's details.
            if not values["mac"] or previous.get("mac") != values["mac"]:
                previous = {}
            saved = {
                k: values.get(k) or previous.get(k) for k in ("mac", "ip", "hostname")
            }
            history[key] = {"rules": tracker["include"], "values": saved}
        else:
            values = {"last_seen": self.memory["seen"].get(key)}
            if status == "not_home":
                values.update(history.get(key, {}).get("values", {}))
        self.details[key] = values

    async def _async_update_data(self):
        async with self.lock:
            batches = await asyncio.gather(
                *(self.poll(k, c) for k, c in self.clients.items())
            )
            mem = self.memory
            known = set(mem["known"])
            for k, rows in zip(self.clients, batches):
                if k not in mem["initialized"] and k not in self.failed:
                    known.update(r["mac"] for r in rows)
                    mem["initialized"].append(k)
            self.stations = select((r for rows in batches for r in rows), self.stations)
            for key, row in self.stations.items():
                if key not in known and self.cfg["events"]:
                    self.hass.bus.async_fire(
                        DOMAIN + "_new_device", dict(row, detected_at=row["last_seen"])
                    )
            fresh = known.union(self.stations)
            changed = fresh != set(mem["known"])
            mem["known"] = sorted(fresh)
            result = {}
            for obj in self.cfg["groups"]:
                key = obj["id"]
                result[key] = evaluate(obj, self.stations, self.clients, self.failed)
            for tracker in self.cfg["trackers"]:
                key = tracker["id"]
                result[key] = evaluate(
                    tracker, self.stations, self.clients, self.failed
                )
                self.update_details(tracker, result[key])
            marker = (tuple(mem["initialized"]), tuple(mem["paused"]))
            if changed or marker != getattr(self, "marker", None):
                await self.store.async_save(mem)
                self.marker = marker
            elif monotonic() - getattr(self, "saved", 0) >= 300:
                await self.store.async_save(mem)
                self.saved = monotonic()
            return result

    async def save_on_shutdown(self, event):
        async with self.lock:
            await self.store.async_save(self.memory)

    async def stop(self):
        async with self.lock:
            await self.store.async_save(self.memory)
            await asyncio.gather(
                *(
                    self.hass.async_add_executor_job(c.close)
                    for c in self.clients.values()
                )
            )


async def async_setup_entry(hass, entry):
    network = entry.runtime_data = Network(hass, entry)
    await network.start()
    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, network.save_on_shutdown)
    )
    ids = network.infos.keys()
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id.split(":")[0] not in ids:
            registry.async_remove(entity.entity_id)
    devices = dr.async_get(hass)
    for key, info in network.infos.items():
        if "default_name" not in info:
            continue
        if hasattr(devices, "async_get_device_by_connection"):
            device = devices.async_get_device_by_connection(
                next(iter(info["connections"])), entry.entry_id
            )
        else:
            device = devices.async_get_device(connections=info["connections"])
            if device and device.config_entries != {entry.entry_id}:
                continue
        if device and key not in network.shared:
            # Follow tracker renames only on devices we own exclusively.
            devices.async_update_device(device.id, name=info["default_name"])
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    used = {
        entity.device_id
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if device.id not in used:
            if hasattr(device, "config_entry_id"):
                devices.async_remove_device(device.id)
            else:
                devices.async_update_device(
                    device.id, remove_config_entry_id=entry.entry_id
                )
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.stop()
        return True
    return False


async def async_remove_entry(hass, entry):
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
