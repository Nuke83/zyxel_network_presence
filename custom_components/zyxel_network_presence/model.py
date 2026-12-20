"""Presence rules. None denotes insufficient IP information."""

import re
from collections import defaultdict
from functools import lru_cache
from ipaddress import IPv4Address, IPv4Network


def mac(value, prefix=False):
    parts = value.strip().upper().replace("-", ":").split(":")
    if len(parts) != 6 or not all(
        re.fullmatch("[0-9A-F]{2}", x) or (prefix and x == "*") for x in parts
    ):
        raise ValueError
    if "*" in parts and (
        parts[0] == "*" or any(x != "*" for x in parts[parts.index("*") :])
    ):
        raise ValueError
    return ":".join(parts)


@lru_cache(maxsize=512)
def bounds(spec):
    if "-" in spec:
        lo, hi = map(IPv4Address, spec.split("-"))
        if lo > hi:
            raise ValueError
        return lo, hi
    net = IPv4Network(spec, strict=False)
    return net.network_address, net.broadcast_address


def match(rule, row):
    if any(rule.get(k) and rule[k] != row[k] for k in ("ap", "ssid")):
        return False
    m = rule.get("mac")
    hit = not m or row["mac"].startswith(m.split("*")[0])
    if not rule.get("ip"):
        return hit
    if m and hit == (rule.get("mode") == "or"):
        return hit
    if not row.get("ip"):
        return None
    lo, hi = bounds(rule["ip"])
    return lo <= IPv4Address(row["ip"]) <= hi


def any_rule(rules, row, default):
    if not rules:
        return default
    results = {match(r, row) for r in rules}
    return True if True in results else None if None in results else False


def select(rows, previous):
    by_mac = defaultdict(list)
    for r in rows:
        by_mac[r["mac"]].append(r)
    result = {}
    for key, items in by_mac.items():
        if all(r.get("rssi") is not None for r in items):
            best = max(r["rssi"] for r in items)
            items = [r for r in items if r["rssi"] == best]
        result[key] = next(
            (r for r in items if r["ap"] == previous.get(key, {}).get("ap")), items[0]
        )
    return result


def evaluate(obj, stations, active, failed):
    inc = obj["include"]
    exc = obj.get("exclude", [])
    scope = set(active)
    if inc and all(r.get("ap") for r in inc):
        scope.intersection_update(r["ap"] for r in inc)
    if not obj["enabled"] or not scope:
        return "unavailable", "unavailable", []
    scope.difference_update(
        r["ap"]
        for r in exc
        if r.get("ap") and not any(r.get(k) for k in ("mac", "ip", "ssid"))
    )
    hits = []
    incomplete = False
    for row in stations.values():
        if row["ap"] not in scope:
            continue
        yes = any_rule(inc, row, True)
        no = any_rule(exc, row, False)
        if yes is False or no is True:
            continue
        if yes is None or no is None:
            incomplete = True
        else:
            hits.append(row)
    problem = (
        "unavailable"
        if scope.intersection(failed)
        else "unknown"
        if incomplete
        else None
    )
    return (
        "home" if hits else problem or "not_home",
        problem if problem else len(hits),
        hits,
    )


def common_values(rows):
    """Only expose values shared by every matching station."""
    values = {}
    for field, value in rows[0].items():
        values[field] = value if all(row.get(field) == value for row in rows) else None
    values["last_seen"] = max(row["last_seen"] for row in rows)
    return values
