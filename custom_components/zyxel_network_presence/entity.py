from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity


class PresenceEntity(CoordinatorEntity):
    def __init__(self, network, obj, field, label="", diagnostic=False):
        super().__init__(network)
        self.key = obj["id"]
        self.field = field
        self.diagnostic = diagnostic
        self._attr_unique_id = self.key + ":" + field
        self._attr_name = (obj["name"] + " " + label).strip()
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def result(self):
        return self.coordinator.data[self.key]

    @property
    def available(self):
        if not super().available:
            return False
        if self.diagnostic:
            diag = self.coordinator.diag.get(self.key)
            return diag is not None and (self.field != "count" or not diag["error"])
        return self.result[int(self.field == "count")] != "unavailable"

    @property
    def extra_state_attributes(self):
        if self.diagnostic:
            return {}
        if self.field == "tracker":
            return (
                self.result[2][0]
                if self.result[2]
                else {"last_seen": self.coordinator.memory["seen"].get(self.key)}
            )
        return {
            "devices": [
                {k: r.get(k) for k in ("mac", "ip", "hostname", "access_point")}
                for r in self.result[2]
            ]
        }
