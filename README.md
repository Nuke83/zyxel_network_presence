# Zyxel Network Presence

Track which devices are connected to your Wi-Fi network and use their presence
to trigger Home Assistant automations. This custom integration polls one or
more Zyxel NWA50AX Pro access points in standalone mode over local HTTPS.

Tested with firmware V7.12(1), Home Assistant Container 2026.12.2, and
Frontend 20261125.5. The browser test used the German interface to set up
one access point with certificate verification disabled and create a device
tracker. The integration uses the access point’s internal web interface,
so firmware updates may require changes to the integration.

## Development & AI Transparency

Nuke83 conceived the project, defined its requirements, made the functional
decisions, and provided the hardware and environment for real-world testing.

OpenAI Codex (ChatGPT) generated the implementation, documentation, and
automated tests through an interactive development process with Nuke83.

Nuke83 is the project owner and maintainer and takes responsibility for
publishing and maintaining the integration.

## Installation

Choose one of the following installation methods, then follow the setup steps.

### Home Assistant Marketplace

Once the project is available in a public GitHub repository, you can install
it directly from a link. The Marketplace requires the `hacs.json` file in the
repository root.

1. Go to **Settings → Marketplace** and select **Add from link** in the upper
   right. Connect your GitHub account if prompted.
2. Enter the GitHub URL or `owner/repository` and select **Add**. If prompted
   for the repository type, select **Integration**.
3. Open the repository in the Marketplace and select **Install**.

See the [Marketplace documentation](https://www.home-assistant.io/integrations/marketplace/#custom-repositories)
for details.

### Manual installation

Extract the installation ZIP into your Home Assistant configuration directory.
Alternatively, copy `custom_components/zyxel_network_presence` from this
repository to `/config/custom_components/zyxel_network_presence`.

Check that the manifest is at
`/config/custom_components/zyxel_network_presence/manifest.json`.

## Setup

1. Restart Home Assistant.
2. Go to **Settings → Devices & services → Add integration** and search for
   **Zyxel Network Presence**.
3. Enter a name, the access point’s IPv4 address or hostname without
   `https://`, and the credentials of a local account that can read the
   connected device list.
4. If the access point uses a self-signed certificate, you can turn off
   **Verify TLS certificate** for that access point. The connection remains
   encrypted, but Home Assistant no longer verifies the access point’s identity.
5. Under **Configure → Device trackers**, select a detected device or choose
   **＋ Neu** (New) to enter a filter manually. Name the tracker and save it.
6. To associate the tracker with a person, go to **Settings → People**.

Home Assistant stores the credentials in the local configuration entry.
The integration does not read credentials from project files. The `.env`
file is for local development only and should stay out of the installation ZIP.

## Configuration

- **Settings** lets you change the polling interval (15 seconds by default)
  and enable the optional `zyxel_network_presence_new_device` event.
- **Access Points** lists access points in setup order. To replace hardware
  while keeping existing assignments, edit the entry and enter the new
  connection details. Leave the password blank to keep the current password.
  If the address and credentials are unchanged, select **Replace hardware**
  to check the device identifier again.
- **Groups** provides a presence sensor and a device count for each group.
  Use **Action** to add, edit, or remove rules, then select **Speichern** (Save).
  Without inclusion rules, the group considers all connected devices.
  Otherwise, a device must match at least one inclusion rule. Exclusions
  always take priority. Each MAC address counts once.
- **Forget device** removes an absent device from the list of known devices
  while keeping its trackers. This option requires at least one enabled
  access point and a successful poll of every enabled access point.

### Example group

Create a group called **Guests**. Add an inclusion rule with the SSID
`Guests` and the IPv4 range `192.168.10.20-192.168.10.99`. To exclude devices
whose MAC addresses start with `AA:BB:CC`, add an exclusion rule with
`AA:BB:CC:*:*:*`.

You can also use individual addresses or subnets such as `192.168.10.0/24`.
Some rule labels appear in German even in the English interface.
Choose **Einschließen** (Include) or **Ausschließen** (Exclude).
Within each rule, combine MAC and IP criteria with **UND** (AND) or **ODER** (OR). An SSID or
access point filter further narrows the match.

## Automations

### Turn on a light when a device connects

Create a state trigger for the tracker changing from `not_home` to `home`.
For the reverse transition, use the trigger’s **For** field to require a
minimum absence before turning the light off. The integration reports changes
on the next poll without adding a delay.

A confirmed match establishes presence. If there is no confirmed match,
missing IP data can result in `unknown`, while an incomplete poll can result
in `unavailable`. The group’s `devices` attribute lists confirmed matches.

### Notify me when a new device connects

Enable new device events in **Settings** and use
`zyxel_network_presence_new_device` as the event trigger. For example, use
this template in a notification message:

```jinja
Detected {{ trigger.event.data.mac }} on {{ trigger.event.data.ssid }}.
```

Other event fields include `ip`, `hostname`, `access_point`, `rssi`, `band`,
and `detected_at`. The first successful poll of each newly added access point
records existing devices without firing events. Devices that rotate their
private MAC addresses may trigger additional notifications.

## Devices and upgrades

Version 0.2.0 groups entities on device pages automatically. Existing entity
IDs and custom names are preserved. Each access point has five diagnostic
entities. Each group has a virtual device with presence and count. Discovering
a Wi-Fi station alone does not create a device.

Each configured tracker has a presence entity and six enabled diagnostic
sensors for IP address, MAC address, hostname, access point, SSID and last
seen. Trackers requiring the same exact MAC address share a device within
the integration. Core 2026.12.3 keeps separate registry entries for different
integrations even when their MAC addresses match. An IP-only filter, a MAC prefix, an SSID
alone or a MAC OR IP rule gets a separate device even with only one match.

For multiple matches, conflicting details are unknown. When a device leaves,
its last known addresses, hostname and last sighting remain available across
restarts. The access point and SSID become unknown. If tracking is paused or
an outage prevents determining presence, the detail sensors are unavailable.

## Diagnostics

Each access point has sensors for connection status, the last successful
poll, connected device count, polling duration, and the last error.
An empty but valid device list counts as a successful poll.
After the first successful station poll per load, the integration attempts
to read optional serial, version and MAC information. Unsupported fields
are omitted. The device page links to the access point’s HTTPS interface.

If an access point explicitly rejects the credentials, polling pauses for
that access point until you sign in again. Home Assistant retries network
failures automatically.

The `connection_time` attribute contains the raw time value reported by the
access point. The tested firmware did not provide a dedicated hostname field.
See the [specification in German](docs/spezifikation.md) for details on
failure handling and filter rules.

## Tests

Run `make test` with Python 3.14, uv and Make installed. The target checks
the latest Home Assistant release on PyPI on every run, installs that exact Home
Assistant Core version in `.venv-stable` and runs the full test suite.
It requires network access and fails if the stable release cannot be verified.

The tests use simulated Wi-Fi clients and a temporary Home Assistant
configuration directory.
