# Network ZTP Lab

A zero-touch provisioning (ZTP) lab: a factory-default Cisco Catalyst 2960 is plugged in, finds the provisioning server by DHCP, downloads its own generated config over TFTP, and applies it with no console work.

Built on a Dell PowerEdge R610 (Ubuntu Server 24.04) with an isolated lab network. The design follows common large-scale network automation patterns: inventory as the source of truth, templated config generation, a validated "golden" config, and strict separation between generating and deploying.

## Pipeline

    inventory (YAML) -> template (Jinja2) -> generate -> validate -> publish -> DHCP/TFTP -> switch

Everything up to "validate" only writes to `output/`. Only a config that passes validation can be published to the TFTP directory.

## What it demonstrates

- **Generation separate from deployment.** The generator can never touch the TFTP root. Publishing is its own step with its own gate.
- **Validation gate.** A config is refused unless it has no unfilled variables, contains the required lines, contains no secrets, and ends correctly. A test checks the output against a known-good file.
- **Safe publishing.** Files are copied atomically (temp file, then rename) so a switch never downloads a half-written config. Each publish keeps a timestamped history copy for rollback.
- **Identity by MAC.** dnsmasq maps the switch's VLAN 1 MAC to its own config file. Unknown devices get an address but no config.
- **Strict templating.** Jinja2 runs with `StrictUndefined`, so a missing variable is an error, not a silent blank.

## Repository layout

| Path | Purpose |
| --- | --- |
| `inventory/skus/` | One YAML file per hardware model: platform, template, port ranges |
| `inventory/devices/` | One YAML file per device: hostname, MAC, management IP, interfaces |
| `templates/` | Jinja2 config templates |
| `ztp/generate.py` | Renders a device's golden config into `output/` |
| `ztp/validate.py` | Read-only checks on a generated config |
| `ztp/publish.py` | Validates, saves history, and atomically publishes to the TFTP root |
| `tests/expected/` | Known-good generated output used as a regression fixture |
| `server/ztp-lab.conf` | dnsmasq DHCP/TFTP config with the per-device boot mapping |

## Usage

    python ztp/generate.py lab-access-sw01
    python ztp/validate.py lab-access-sw01
    python ztp/publish.py lab-access-sw01
    python ztp/postcheck.py lab-access-sw01
    python ztp/rollback.py lab-access-sw01

`validate` and `publish` exit non-zero on failure, so they chain safely: `validate && publish`.

Setup: `python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`

## Lab environment

- Server: Dell PowerEdge R610, Ubuntu Server 24.04, dnsmasq for DHCP and TFTP bound to the lab NIC only
- Target: Cisco Catalyst 2960 (WS-C2960-24TC-L, IOS 12.2(55)SE12) using IOS AutoInstall over DHCP
- Lab network isolated from the home network

## Roadmap

- [x] Inventory, template, generator, validator, publish gate
- [x] Per-device DHCP mapping and end-to-end boot
- [x] Post-deployment validation: compare the switch's running config with its golden config (Netmiko), ignoring volatile lines
- [x] Rollback procedure
- [ ] Generate DHCP host entries from the inventory
- [ ] NetBox as an inventory source
- [ ] Device health acceptance checks and CI
