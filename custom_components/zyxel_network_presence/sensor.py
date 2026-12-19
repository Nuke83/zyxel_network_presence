from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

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
    fields = {
        "success": "Letzte erfolgreiche Abfrage",
        "count": "Geräte",
        "duration": "Abfragedauer",
        "error": "Letzter Fehler",
    }
    async_add_entities(
        [Value(n, a, k, v, True) for a in n.cfg["aps"] for k, v in fields.items()]
        + [Value(n, g, "count", "Anzahl") for g in n.cfg["groups"]]
    )


class Value(PresenceEntity, SensorEntity):
    @property
    def available(self):
        # HA omits dynamic attributes on unavailable entities. Preserve partial
        # results while publishing the unavailable state for the count.
        if (
            not self.diagnostic
            and self.coordinator.last_update_success
            and self.result[2]
        ):
            return True
        return super().available

    def __init__(self, *args):
        super().__init__(*args)
        if self.field == "success":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        if self.field == "duration":
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = "ms"

    @property
    def native_value(self):
        if not self.diagnostic:
            return None if self.result[1] == "unknown" else self.result[1]
        value = self.coordinator.diag[self.key][self.field]
        return ERRORS.get(value, "Kein Fehler") if self.field == "error" else value
