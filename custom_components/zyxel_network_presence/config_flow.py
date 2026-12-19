"""UI for the shared network, individual trackers and group rules."""

import re
from copy import deepcopy
from uuid import uuid4

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import DOMAIN
from .client import Failure, probe
from .model import bounds, mac

REQ = vol.Required
OPT = vol.Optional
PASSWORD = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)
NAME = vol.All(str, vol.Strip, vol.Length(min=1, max=80))
HOST = vol.All(str, vol.Strip, vol.Lower)


def ap_fields(old):
    return {
        REQ("name", default=old.get("name", "Zyxel")): NAME,
        REQ("host", default=old.get("host", "")): HOST,
        REQ("username", default=old.get("username", "admin")): NAME,
        (OPT("password") if old else REQ("password")): PASSWORD,
        REQ("verify", default=old.get("verify", True)): bool,
        REQ("enabled", default=old.get("enabled", True)): bool,
    }


async def validate(hass, ap, aps, old):
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", ap["host"]):
        raise Failure("cannot_connect")
    if not ap.get("password"):
        raise Failure("invalid_auth")
    others = [a for a in aps if a["id"] != ap["id"]]
    if any(a["host"] == ap["host"] for a in others):
        raise Failure("duplicate")
    if old and all(old[k] == ap[k] for k in ("host", "username", "password", "verify")):
        return
    ap.update(await hass.async_add_executor_job(probe, ap))
    for other in others:
        if other.get("hardware") and ap["hardware"]:
            same = other["hardware"] == ap["hardware"]
        else:
            same = other["address"] == ap["address"]
        if same:
            raise Failure("duplicate")


def named(obj):
    return {
        REQ("name", default=obj.get("name", "")): NAME,
        REQ("enabled", default=obj.get("enabled", True)): bool,
    }


def rule_fields(rule):
    return {
        OPT(k, description={"suggested_value": rule[k]}) if rule.get(k) else OPT(k): str
        for k in ("mac", "ip", "ssid")
    } | {
        REQ("mode", default=rule.get("mode", "and")): vol.In(
            {"and": "UND", "or": "ODER"}
        )
    }


def make_rule(data):
    rule = {k: data[k] for k in ("mac", "ip", "ssid", "ap", "mode") if data.get(k)}
    if rule.get("ap") == "*":
        del rule["ap"]
    if "mac" in rule:
        rule["mac"] = mac(rule["mac"], True)
    if "ip" in rule:
        rule["ip"] = rule["ip"].strip()
        bounds(rule["ip"])
    if not rule.keys() - {"mode"}:
        raise ValueError
    return rule


async def resume(n, key):
    async with n.lock:
        if key in n.memory["paused"]:
            n.memory["paused"].remove(key)
            await n.store.async_save(n.memory)


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Options()

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors = {}
        if user_input is not None:
            ap = dict(user_input, id=uuid4().hex)
            try:
                await validate(self.hass, ap, [], {})
            except Failure as err:
                errors["base"] = str(err)
            else:
                return self.async_create_entry(
                    title="Zyxel Network Presence",
                    data={},
                    options={
                        "aps": [ap],
                        "groups": [],
                        "trackers": [],
                        "events": False,
                        "interval": 15,
                    },
                )
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema(ap_fields({})), errors=errors
        )

    async def async_step_reauth(self, user_input):
        self.target = user_input["ap"]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        entry = self._get_reauth_entry()
        cfg = deepcopy(dict(entry.options))
        ap = next((x for x in cfg["aps"] if x["id"] == self.target), None)
        if not ap:
            return self.async_abort(reason="removed")
        errors = {}
        if user_input:
            ap.update(user_input)
            try:
                await validate(self.hass, ap, cfg["aps"], {})
            except Failure as err:
                errors["base"] = str(err)
            else:
                await resume(entry.runtime_data, self.target)
                return self.async_update_reload_and_abort(entry, options=cfg)
        return self.async_show_form(
            step_id="reauth_confirm",
            description_placeholders={"name": ap["name"]},
            data_schema=vol.Schema(
                {
                    REQ("username", default=ap["username"]): NAME,
                    REQ("password"): PASSWORD,
                }
            ),
            errors=errors,
        )


class Options(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        self.cfg = deepcopy(dict(self.config_entry.options))
        self.n = self.config_entry.runtime_data
        return self.async_show_menu(
            step_id="init",
            menu_options=["settings", "aps", "trackers", "groups", "forget"],
        )

    def form(self, step, fields, error=None, **kwargs):
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema(fields),
            errors={"base": error} if error else {},
            **kwargs,
        )

    def finish(self):
        return self.async_create_entry(title="", data=self.cfg)

    async def async_step_settings(self, user_input=None):
        if user_input:
            self.cfg.update(user_input)
            return self.finish()
        return self.form(
            "settings",
            {
                REQ("interval", default=self.cfg["interval"]): vol.All(
                    vol.Coerce(int), vol.Range(min=1)
                ),
                REQ("events", default=self.cfg["events"]): bool,
            },
        )

    async def async_step_aps(self, user_input=None):
        return await self.pick("aps", user_input)

    async def async_step_trackers(self, user_input=None):
        return await self.pick("trackers", user_input)

    async def async_step_groups(self, user_input=None):
        return await self.pick("groups", user_input)

    async def pick(self, kind, data):
        self.kind = kind
        items = self.cfg[kind]
        if not data:
            choices = {"new": "＋ Neu"} | {x["id"]: x["name"] for x in items}
            if kind == "trackers":
                choices.update(
                    {
                        m: f"{m} · {r['ip'] or '–'} · {r['ssid']}"
                        for m, r in self.n.stations.items()
                    }
                )
            return self.form(kind, {REQ("item"): vol.In(choices)})
        key = data["item"]
        self.old = next((x for x in items if x["id"] == key), {})
        self.obj = deepcopy(self.old) or {"id": uuid4().hex, "enabled": True}
        if kind == "groups":
            self.obj.setdefault("include", [])
            self.obj.setdefault("exclude", [])
        if kind == "trackers" and ":" in key:
            self.obj.update(name=key, include=[{"mac": key}])
        if self.old:
            return await self.async_step_manage()
        return await self.async_step_edit()

    async def async_step_manage(self, user_input=None):
        return self.async_show_menu(step_id="manage", menu_options=["edit", "delete"])

    async def async_step_edit(self, user_input=None):
        if self.kind == "aps":
            return await self.async_step_ap()
        if self.kind == "trackers":
            return await self.async_step_tracker()
        return await self.async_step_group()

    def save(self):
        items = self.cfg[self.kind]
        if self.old:
            items[items.index(self.old)] = self.obj
        else:
            items.append(self.obj)
        return self.finish()

    async def async_step_ap(self, user_input=None):
        error = None
        if user_input:
            candidate = self.obj | user_input
            if not candidate.get("password"):
                candidate["password"] = self.old.get("password", "")
            paused = self.obj["id"] in self.n.memory["paused"]
            check = candidate.pop("replace", False) or (
                paused and user_input.get("password")
            )
            try:
                await validate(
                    self.hass, candidate, self.cfg["aps"], {} if check else self.old
                )
            except Failure as err:
                error = str(err)
            else:
                if paused and (
                    check
                    or any(
                        candidate[k] != self.old.get(k)
                        for k in ("host", "username", "verify")
                    )
                ):
                    await resume(self.n, candidate["id"])
                    if candidate == self.old:
                        await self.n.async_refresh()
                self.obj = candidate
                return self.save()
        fields = ap_fields(self.old)
        if self.old:
            fields[OPT("replace", default=False)] = bool
        return self.form("ap", fields, error)

    async def async_step_tracker(self, user_input=None):
        if user_input:
            try:
                rule = make_rule(user_input)
            except ValueError:
                return self.form(
                    "tracker", named(user_input) | rule_fields(user_input), "bad_rule"
                )
            self.obj.update(
                name=user_input["name"], enabled=user_input["enabled"], include=[rule]
            )
            return self.save()
        return self.form(
            "tracker", named(self.obj) | rule_fields(self.obj.get("include", [{}])[0])
        )

    def rule_label(self, r):
        labels = {a["id"]: a["name"] for a in self.cfg["aps"]}
        return " · ".join(
            filter(
                None,
                [
                    labels.get(r.get("ap")),
                    r.get("ssid"),
                    r.get("mac"),
                    ("ODER" if r.get("mode") == "or" else "UND")
                    if r.get("mac") and r.get("ip")
                    else "",
                    r.get("ip"),
                ],
            )
        )

    async def async_step_group(self, user_input=None):
        if user_input:
            self.obj.update(name=user_input["name"], enabled=user_input["enabled"])
            action = user_input["action"]
            if action == "save":
                return self.save()
            self.side, index = action.split(":")
            self.index = int(index)
            return await self.async_step_rule()
        options = {"save": "Speichern"}
        for side, label in [("include", "Einschließen"), ("exclude", "Ausschließen")]:
            options[side + ":-1"] = label + " — neue Regel"
            for i, r in enumerate(self.obj[side]):
                options[f"{side}:{i}"] = label + " · " + self.rule_label(r)
        return self.form(
            "group",
            named(self.obj) | {REQ("action", default="save"): vol.In(options)},
            description_placeholders={
                "rules": "\n\n".join(
                    options[k] for k in options if ":" in k and not k.endswith(":-1")
                )
                or "–"
            },
        )

    async def async_step_rule(self, user_input=None):
        rules = self.obj[self.side]
        old = rules[self.index] if self.index >= 0 else {}
        error = None
        if user_input:
            if user_input.get("remove"):
                rules.pop(self.index)
                return await self.async_step_group()
            try:
                r = make_rule(user_input)
            except ValueError:
                error = "bad_rule"
            else:
                if old:
                    rules[self.index] = r
                else:
                    rules.append(r)
                return await self.async_step_group()
        fields = rule_fields(user_input or old)
        fields[REQ("ap", default=old.get("ap", "*"))] = vol.In(
            {"*": "Alle"} | {a["id"]: a["name"] for a in self.cfg["aps"]}
        )
        if old:
            fields[OPT("remove", default=False)] = bool
        return self.form("rule", fields, error)

    async def async_step_delete(self, user_input=None):
        if self.kind == "aps":
            refs = [
                g["name"]
                for g in self.cfg["groups"]
                if any(
                    r.get("ap") == self.obj["id"] for r in g["include"] + g["exclude"]
                )
            ]
            if refs:
                return self.async_abort(
                    reason="referenced",
                    description_placeholders={"groups": ", ".join(refs)},
                )
        if user_input is not None:
            self.cfg[self.kind].remove(self.old)
            return self.finish()
        return self.form(
            "delete", {}, description_placeholders={"name": self.old["name"]}
        )

    async def async_step_forget(self, user_input=None):
        n = self.n
        async with n.lock:
            if not n.clients or n.failed:
                return self.async_abort(reason="offline")
            missing = sorted(set(n.memory["known"]) - n.stations.keys())
            if not missing:
                return self.async_abort(reason="empty")
            if user_input:
                if user_input["mac"] not in missing:
                    return self.async_abort(reason="connected")
                n.memory["known"].remove(user_input["mac"])
                await n.store.async_save(n.memory)
                return self.finish()
            return self.form("forget", {REQ("mac"): vol.In(missing)})
