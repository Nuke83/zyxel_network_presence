from homeassistant.components.device_tracker import SourceType

try:
    from homeassistant.components.device_tracker import BaseTrackerEntity
except ImportError:  # Core 2026.2
    from homeassistant.components.device_tracker.config_entry import BaseTrackerEntity

from .entity import PresenceEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        Tracker(entry.runtime_data, x, "tracker") for x in entry.options["trackers"]
    )


class Tracker(PresenceEntity, BaseTrackerEntity):
    _attr_source_type = SourceType.ROUTER
    _attr_entity_category = None

    @property
    def is_connected(self):
        return self.result[0] == "home"

    @property
    def state(self):
        return None if self.result[0] == "unknown" else self.result[0]
