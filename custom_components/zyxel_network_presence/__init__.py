"""Zyxel Network Presence."""

import asyncio
import logging
from datetime import timedelta
from time import monotonic

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt

from .client import Client, Failure
from .model import evaluate, select

DOMAIN = "zyxel_network_presence"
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
            for obj in self.cfg["trackers"] + self.cfg["groups"]:
                key = obj["id"]
                result[key] = evaluate(obj, self.stations, self.clients, self.failed)
                if result[key][2]:
                    mem["seen"][key] = result[key][2][0]["last_seen"]
            marker = (tuple(mem["initialized"]), tuple(mem["paused"]))
            if changed or marker != getattr(self, "marker", None):
                await self.store.async_save(mem)
                self.marker = marker
            elif monotonic() - getattr(self, "saved", 0) >= 300:
                await self.store.async_save(mem)
                self.saved = monotonic()
            return result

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
    ids = {o["id"] for k in ("aps", "trackers", "groups") for o in entry.options[k]}
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id.split(":")[0] not in ids:
            registry.async_remove(entity.entity_id)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.stop()
        return True
    return False


async def async_remove_entry(hass, entry):
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
