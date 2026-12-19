from homeassistant.components.device_tracker import ScannerEntity
from homeassistant.components.device_tracker.const import SourceType

from .entity import PresenceEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        Tracker(entry.runtime_data, x, "tracker") for x in entry.options["trackers"]
    )


class Tracker(PresenceEntity, ScannerEntity):
    _attr_source_type = SourceType.ROUTER
    # Users explicitly select these trackers during setup.
    _attr_entity_registry_enabled_default = True

    @property
    def unique_id(self) -> str:
        """Identify the saved tracker even when no MAC address is available."""
        return self._attr_unique_id

    @property
    def is_connected(self):
        return self.result[0] == "home"

    @property
    def state(self):
        return None if self.result[0] == "unknown" else self.result[0]
