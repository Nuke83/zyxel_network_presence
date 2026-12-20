from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.util import dt

from .entity import PresenceEntity

ERRORS = {
    "invalid_auth": "Anmeldung fehlgeschlagen",
    "login_failed": "Anmeldung nicht bestätigt",
    "certificate": "Zertifikatsfehler",
    "cannot_connect": "Verbindungsfehler",
    "invalid_response": "Ungültige Geräteliste",
}


async def async_setup_entry(hass, entry, async_add_entities):
    n = entry.runtime_data
    async_add_entities(
        [
            Value(n, a, k, ap=True)
            for a in n.cfg["aps"]
            for k in ("success", "count", "duration", "error")
        ]
        + [Value(n, g, "count") for g in n.cfg["groups"]]
        + [
            Value(n, t, k, detail=True)
            for t in n.cfg["trackers"]
            for k in ("ip", "mac", "hostname", "access_point", "ssid", "last_seen")
        ]
    )


class Value(PresenceEntity, SensorEntity):
    @property
    def available(self):
        # HA omits dynamic attributes on unavailable entities. Preserve partial
        # results while publishing the unavailable state for the count.
        if (
            not self.ap
            and not self.detail
            and self.coordinator.last_update_success
            and self.result[2]
        ):
            return True
        return super().available

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.field in ("success", "last_seen"):
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        if self.field == "duration":
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = "ms"

    @property
    def native_value(self):
        if self.detail:
            value = self.coordinator.details[self.key].get(self.field)
            if self.field == "last_seen" and value:
                return dt.parse_datetime(value)
            return value
        if not self.ap:
            return None if self.result[1] == "unknown" else self.result[1]
        value = self.coordinator.diag[self.key][self.field]
        return ERRORS.get(value, "Kein Fehler") if self.field == "error" else value
