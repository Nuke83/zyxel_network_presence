from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity


class PresenceEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, network, obj, field, *, ap=False, detail=False):
        super().__init__(network)
        self.key = obj["id"]
        self.field = field
        self.ap = ap
        self.detail = detail
        self._attr_unique_id = self.key + ":" + field
        self._attr_device_info = network.infos[self.key]
        self._attr_translation_key = "ap_count" if ap and field == "count" else field
        if self.key in network.shared:
            self._attr_translation_key = "shared_" + field
            self._attr_translation_placeholders = {"tracker": obj["name"]}
        if ap or detail:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def result(self):
        return self.coordinator.data[self.key]

    @property
    def available(self):
        if not super().available:
            return False
        if self.ap:
            diag = self.coordinator.diag.get(self.key)
            return diag is not None and (self.field != "count" or not diag["error"])
        return self.result[int(self.field == "count")] != "unavailable"

    @property
    def extra_state_attributes(self):
        if self.ap or self.detail:
            return {}
        if self.field == "tracker":
            return self.coordinator.details[self.key]
        return {
            "devices": [
                {k: r.get(k) for k in ("mac", "ip", "hostname", "access_point")}
                for r in self.result[2]
            ]
        }
