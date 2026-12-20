"""Registry identities are determined by configuration, never by poll results."""

from collections import Counter

from homeassistant.helpers import device_registry as dr

DOMAIN = "zyxel_network_presence"


def required_mac(tracker):
    rules = tracker["include"]
    if len(rules) != 1:
        return None
    rule = rules[0]
    address = rule.get("mac")
    if not address or "*" in address or (rule.get("ip") and rule.get("mode") == "or"):
        return None
    return address


def device_infos(cfg):
    infos = {}
    shared = set()
    for ap in cfg["aps"]:
        info = dr.DeviceInfo(
            identifiers={(DOMAIN, ap["id"])},
            name=ap["name"],
            manufacturer="Zyxel",
            configuration_url="https://" + ap["host"],
        )
        infos[ap["id"]] = info
    for group in cfg["groups"]:
        infos[group["id"]] = dr.DeviceInfo(
            identifiers={(DOMAIN, group["id"])},
            name=group["name"],
            entry_type=dr.DeviceEntryType.SERVICE,
        )
    counts = Counter(required_mac(t) for t in cfg["trackers"])
    for tracker in cfg["trackers"]:
        key = tracker["id"]
        if address := required_mac(tracker):
            # Do not attach the mutable tracker ID to a shared physical device.
            # Otherwise changing the filter could merge two different phones.
            infos[key] = dr.DeviceInfo(
                connections={(dr.CONNECTION_NETWORK_MAC, address)},
                default_name=tracker["name"],
            )
            if counts[address] > 1:
                shared.add(key)
        else:
            infos[key] = dr.DeviceInfo(
                identifiers={(DOMAIN, key)}, name=tracker["name"]
            )
    return infos, shared
