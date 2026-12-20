"""Read the standalone Zyxel station table without executing JavaScript."""

import ast
import hashlib
import re
import socket
from html.parser import HTMLParser
from ipaddress import IPv4Address
from urllib.parse import urlsplit

import requests

from .model import mac


class Failure(Exception):
    """Only public error codes, never response content."""


class Form(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if (
            tag == "input"
            and a.get("name")
            and a.get("type") not in ("checkbox", "button", "submit")
        ):
            self.fields[a["name"]] = a.get("value", "")


def parse(text):
    try:
        # Keep the JS assignment outside the literal parser.
        m = re.search(
            r"(?:^|\s)(?:var\s+)?zyshdata0\s*=\s*(\[.*?\])\s*(?:;|$)", text, re.DOTALL
        )
        if not m or len(text) > 2000000:
            raise ValueError
        data = ast.literal_eval(m[1])
        if not isinstance(data, list) or len(data) != 1:
            raise ValueError
        rows = data[0]["_index"]
        if not isinstance(rows, list):
            raise TypeError
        result = []
        for item in rows:
            addr = item.get("_IPv4")
            if addr in (None, "", "-", "0.0.0.0", "N/A"):
                addr = None
            else:
                addr = str(IPv4Address(addr))
            signal = re.search(r"-?\d+", str(item.get("_RSSI_dBm")))
            result.append(
                {
                    "mac": mac(item["_MAC"]),
                    "ip": addr,
                    "ssid": item["_SSID"],
                    "rssi": int(signal[0]) if signal else None,
                    "band": item.get("_Band"),
                    "connection_time": item.get("_Time"),
                    "hostname": item.get("_Hostname") or None,
                }
            )
        return result
    except (
        ValueError,
        TypeError,
        SyntaxError,
        KeyError,
        AttributeError,
        IndexError,
        RecursionError,
    ):
        raise Failure("invalid_response") from None


class Client:
    def __init__(self, ap):
        self.ap = ap
        self.base = "https://" + ap["host"]
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers["Referer"] = self.base + "/"
        self.logged = False

    def request(self, path, data=None):
        try:
            r = self.session.request(
                "POST" if data is not None else "GET",
                self.base + path,
                data=data,
                timeout=(4, 8),
                verify=self.ap["verify"],
                allow_redirects=False,
            )
        except requests.exceptions.SSLError:
            raise Failure("certificate") from None
        except requests.RequestException:
            raise Failure("cannot_connect") from None
        if r.status_code >= 500:
            raise Failure("cannot_connect")
        return r

    def login(self):
        r = self.request("/")
        form = Form()
        form.feed(r.text)
        if not {"username", "pwd", "password", "CSRFToken"} <= form.fields.keys():
            raise Failure("invalid_response")
        pw = self.ap["password"]
        form.fields.update(username=self.ap["username"], pwd=pw, password=pw)
        r = self.request("/", form.fields)
        location = urlsplit(r.headers.get("Location", "")).path
        if (
            r.status_code in (401, 403)
            or re.search(
                r"(invalid (username|password)|login failed|incorrect password)",
                r.text,
                re.IGNORECASE,
            )
            and not r.is_redirect
        ):
            raise Failure("invalid_auth")
        if not r.is_redirect or not location.endswith("/index/index.html"):
            raise Failure("login_failed")
        self.logged = True

    def read(self):
        for attempt in range(2):
            reused = self.logged
            if not reused:
                self.login()
            r = self.request(
                "/cgi-bin/zysh-cgi",
                {
                    "filter": "js2",
                    "cmd": "show wireless-hal station info",
                    "write": "0",
                },
            )
            if (
                r.status_code in (401, 403)
                or r.is_redirect
                or "<html" in r.text.lower()
            ):
                self.logged = False
                self.session.cookies.clear()
                if not reused or attempt:
                    raise Failure("login_failed")
                continue
            if r.status_code != 200:
                raise Failure("invalid_response")
            return parse(r.text)

    def device_metadata(self):
        """Read optional identity fields without invalidating the station poll."""
        fields = {}
        for command in ("show serial-number", "show version", "show mac"):
            try:
                response = self.request(
                    "/cgi-bin/zysh-cgi",
                    {"filter": "js2", "cmd": command, "write": "0"},
                )
            except Failure:
                break
            if response.status_code == 200:
                fields.update(parse_metadata(response.text))
        return fields

    def close(self):
        try:
            if self.logged:
                self.request("/setuser.cgi?perform=logout")
        except Failure:
            pass
        finally:
            self.logged = False
            self.session.close()


def parse_metadata(text):
    """Only take labelled fields from device-level responses."""
    names = {
        "model": "model",
        "model_name": "model",
        "product_name": "model",
        "firmware_version": "sw_version",
        "fw_version": "sw_version",
        "serial_number": "serial_number",
        "mac_address": "mac",
        "mac": "mac",
    }
    fields = {}
    for key, value in re.findall(
        r"""['"]_([a-zA-Z_]+)['"]\s*:\s*['"]([^'"<>\r\n]{1,128})['"]""", text
    ):
        field = names.get(key.lower())
        if not field or not value.strip():
            continue
        if field == "mac":
            try:
                value = mac(value)
            except ValueError:
                continue
        fields[field] = value.strip()
    return fields


def probe(ap):
    client = Client(ap)
    try:
        try:
            ip = socket.gethostbyname(ap["host"])
        except OSError:
            raise Failure("cannot_connect") from None
        client.read()
        response = client.request(
            "/cgi-bin/zysh-cgi",
            {"filter": "js2", "cmd": "show serial-number", "write": "0"},
        )
        serial = re.search(
            r"""['_"]*_serial_number['"]\s*:\s*['"]([a-zA-Z0-9-]{5,})['"]""",
            response.text,
        )
        return {
            "address": ip,
            "hardware": hashlib.sha256(serial[1].encode()).hexdigest()
            if serial
            else None,
        }
    finally:
        client.close()
