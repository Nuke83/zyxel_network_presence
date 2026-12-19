from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)

from .entity import PresenceEntity


async def async_setup_entry(hass, entry, async_add_entities):
    n = entry.runtime_data
    async_add_entities(
        [Connection(n, a, "connection", "Verbindung", True) for a in n.cfg["aps"]]
        + [Group(n, g, "presence", "Anwesenheit") for g in n.cfg["groups"]]
    )


class Connection(PresenceEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self):
        return not self.coordinator.diag[self.key]["error"]


class Group(PresenceEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PRESENCE

    @property
    def is_on(self):
        return None if self.result[0] == "unknown" else self.result[0] == "home"
