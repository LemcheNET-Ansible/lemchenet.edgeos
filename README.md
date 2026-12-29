<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/LemcheNET-Ansible/.github/main/branding-kit/logos/svg/logo-horizontal-dark.svg">
    <img src="https://raw.githubusercontent.com/LemcheNET-Ansible/.github/main/branding-kit/logos/svg/logo-horizontal-light.svg" alt="Lemche.NET Ansible" height="84">
  </picture>
</p>

# lemchenet.edgeos

Ansible collection for Ubiquiti EdgeOS (EdgeRouter), forked from the EdgeOS plugins of
[`community.network`](https://github.com/ansible-collections/community.network) 5.1.0, which is
unmaintained and deprecated (removal in 6.0.0). GPL-3.0-or-later, like its source.

The first commit imports the upstream files unchanged; `git diff <that commit>` shows every change.

## What's different

| | community.network 5.1.0 | lemchenet.edgeos |
|:--|:--|:--|
| Commit | plain `commit` | `confirm_timeout: N` uses EdgeOS `commit-confirm N`: the router reboots into its saved config unless `edgeos_confirm` runs within N minutes |
| Confirm | – | `edgeos_confirm`: `confirm`, then `save` |
| Before the commit | – | `save_before` (default with `confirm_timeout`): the rollback lands on today's config. Refused while another commit-confirm is pending (EdgeOS would commit anyway, without a rollback of its own) |
| Failed `set` or commit | module fails, configure session left open with a partial candidate | session discarded. After a failed commit the device is read again: EdgeOS can leave it half applied. Then the module says so and the rollback reboot stays; it is only cancelled if nothing changed. `require_saved` refuses the next commit until running and saved are the same |
| `src` with `#` comments | parsed as bracket format (garbage) | comments and blank lines dropped; set/delete lines kept in order |
| `match: none` | ignored | loads every line |
| `src` | templated with Jinja2 (deprecated in ansible.netcommon) | loaded as is; template it first if it needs variables |
| `changed` | true whenever lines were sent | true only if the router's `compare` shows a change |

`edgeos_command` and `edgeos_facts` behave as upstream.

## Install

It is not on Ansible Galaxy yet. Put it in `requirements.yml` with the two collections it needs, so that
nothing has to come from Galaxy:

```yaml
collections:
  - name: https://github.com/LemcheNET-Ansible/lemchenet.edgeos.git
    type: git
    version: v3.1.0
  - name: https://github.com/ansible-collections/ansible.netcommon.git
    type: git
    version: v8.8.1
  - name: https://github.com/ansible-collections/ansible.utils.git
    type: git
    version: v6.1.1
```

```bash
ansible-galaxy collection install -r requirements.yml
```

It needs ansible-core 2.20 or later, and `ansible-pylibssh` or `paramiko` on the control node.

## Use

```yaml
- hosts: edgerouter
  connection: ansible.netcommon.network_cli
  gather_facts: false
  vars:
    ansible_network_os: lemchenet.edgeos.edgeos
  tasks:
    - name: Load with a 10-minute rollback
      lemchenet.edgeos.edgeos_config:
        src: config.sh
        confirm_timeout: 10
      register: router

    - name: Your checks
      ansible.builtin.command: ./verify.sh
      delegate_to: localhost
      changed_when: false

    - name: Keep it
      lemchenet.edgeos.edgeos_confirm:
      when: router.confirm_pending | default(false)
```

In check mode `edgeos_config` loads, runs `compare` and discards: nothing is committed.

## Declare instead of script

`edgeos_config` replays `set` and `delete` lines you write. These modules take one object per task and
compute the lines:

| Area | Modules (`edgeos_…`) |
|:--|:--|
| Firewall | `firewall`, `firewall_group_address`, `firewall_group_network`, `firewall_group_port`, `firewall_group_ipv6_address`, `firewall_group_ipv6_network`, `firewall_ruleset`, `firewall_ipv6_ruleset`, `firewall_modify` |
| NAT | `nat_rule`, `port_forward` |
| Interfaces | `interface_ethernet`, `interface_bonding`, `interface_vif`, `interface_pppoe`, `interface_vti`, `interface_loopback` |
| Routing | `static_route`, `static_route6`, `static_interface_route`, `static_interface_route6`, `static_bfd`, `load_balance_group`, `policy_access_list`, `policy_prefix_list`, `bgp` |
| Services | `dhcp_relay`, `dhcp_server`, `dhcp_server_network`, `dns_forwarding`, `gui`, `lldp`, `snmp`, `ssh`, `unms`, `webproxy` |
| System | `system`, `login_user`, `ntp`, `static_host`, `syslog`, `flow_accounting`, `offload`, `package_repository`, `traffic_analysis`, `traffic_control`, `traffic_control_advanced_queue`, `custom_attribute` |
| VPN | `vpn_ipsec`, `vpn_ipsec_ike_group`, `vpn_ipsec_esp_group`, `vpn_ipsec_site_to_site_peer`, `vpn_l2tp_remote_access` |
| Everything | `gather` (read the device as options), `objects` (declare many of them, or all, in one commit), `purge` (what is not declared), `declare` (any path without a module) |

```yaml
- name: From the internet to the router
  lemchenet.edgeos.edgeos_firewall_ruleset:
    name: WAN_LOCAL
    default_action: drop
    interfaces:
      - interface: eth0
        direction: local
    rules:
      - number: 10
        action: accept
        state: [established, related]
      - number: 20
        action: accept
        protocol: tcp
        source:
          address_group: OFFICE
        destination:
          port: "22"
```

What a declaration means:

- **An option you leave out is left alone.** This holds for the options of the task itself.
- **A list you write is complete.** Entries that are not in it are removed, and each entry is exactly
  what you wrote. An empty list is refused unless `allow_empty: true`.
- **`state: absent` removes the object.** A rule set is also taken off its interfaces. Objects that could
  lock you out (`system`, `ssh`, `gui`, `firewall`) have no `absent`.
- **Secrets are masked,** and one you leave out is never removed.

### Find or remove what is not declared

`edgeos_purge` compares the device with what the tasks declared. It only lists, until you set `remove: true`:

```yaml
- name: The port groups
  lemchenet.edgeos.edgeos_firewall_group_port:
    name: "{{ item.name }}"
    port: "{{ item.port }}"
  loop: "{{ port_groups }}"
  register: ports

- name: Port groups that nobody declared
  lemchenet.edgeos.edgeos_purge:
    declared: ["{{ ports }}"]
    scope: [firewall group port-group]
```

It fails if one of those tasks failed or was skipped, or if nothing is declared under the scope.

### Several objects in one commit

Each task commits on its own, and any change is refused while a `commit-confirm` is pending. With `stage: true` a task
only checks and keeps its object, without contacting the device. `edgeos_objects` then compares and commits all of them
at once:

```yaml
- name: The whole router
  module_defaults:
    group/lemchenet.edgeos.objects:
      stage: true
  block:
    - name: Office addresses
      lemchenet.edgeos.edgeos_firewall_group_address:
        name: OFFICE
        address: [192.0.2.10]

    - name: SSH
      lemchenet.edgeos.edgeos_ssh:
        port: 22

    - name: Commit with a 10-minute rollback
      lemchenet.edgeos.edgeos_objects:
        staged: true
        remove_undeclared: true      # the tasks are the whole configuration
        ignore: [service unms]       # except this
        confirm_timeout: 10
```

It reads the device once, and it can also change secrets. Without `remove_undeclared` it leaves the rest alone and
lists it in `undeclared`. Don't use `remove_undeclared` in a run that skips some of the tasks, for example with `--tags`:
what they declare would be removed.

A firewall group is only deleted in a commit that does nothing else, because EdgeOS fails halfway otherwise. The task
lists such deletions in `deferred`: run it again after the first change is confirmed.

If the objects are data instead of tasks, pass them in `objects`, in the form that `edgeos_gather` returns.

The other modules can do the same with `commit: false`: compute first and commit once.

```yaml
- name: The group
  lemchenet.edgeos.edgeos_firewall_group_address:
    name: OFFICE
    address: [192.0.2.10]
    commit: false
  register: office

- name: The rule set that uses it
  lemchenet.edgeos.edgeos_firewall_ruleset:
    name: WAN_LOCAL
    rules: "{{ wan_local_rules }}"
    commit: false
  register: wan_local

- name: Commit both with a 10-minute rollback
  lemchenet.edgeos.edgeos_config:
    lines: "{{ office.commands + wan_local.commands }}"
    match: none
    confirm_timeout: 10
```

A change that holds a secret is refused with `commit: false`, because Ansible masks it in the result.

Give each object one writer: two sources declaring the same one undo each other.

### Order of tasks

EdgeOS refuses a commit that names something it does not have, so declare in this order:

- **Site-to-site VPN:** `vpn_ipsec_ike_group` and `vpn_ipsec_esp_group`, then `interface_vti` if you route through one,
  then `vpn_ipsec_site_to_site_peer`.
- **PPPoE:** `interface_pppoe`, then the rule sets bound to `pppoe0`.

EdgeOS replaces the plain key of an SNMP v3 user with an encrypted one. Give `plaintext_key` once, then leave it out:
the key stays. With it in the task, every run changes something.

## Operate

| Module | Does |
|:--|:--|
| `edgeos_ping` | Pings from the router; `state: absent` checks that something does not answer |
| `edgeos_traceroute` | Traces a path from the router |
| `edgeos_restart` | Restarts a service |
| `edgeos_reboot` | Reboots now or at a time, or cancels a planned reboot |
| `edgeos_show_facts` | Runs `show` commands and returns facts, structured for 11 of them |

## Change a module

The declarative modules are generated. Edit `plugins/module_utils/network/edgeos/objects.py`, then run
`make generate`. `make test` fails when they are out of date.

## Tests

[CONTRIBUTING.md](CONTRIBUTING.md) has the checks. No container can run EdgeOS, so there are no
integration tests. `tests/live/run` tries the modules of this checkout on a real router: it adds a static
host name and removes it. Without `apply` it only compares.

```bash
ROUTER=192.0.2.1 JUMP=jump.example.com tests/live/run
```

## Status

Versions 1 and 2 were private. [CHANGELOG.rst](CHANGELOG.rst) starts with 3.0.0.

- **Tested:** 182 unit tests and `ansible-test sanity`, with the newest ansible-core and with 2.20.
- **On a router:** used on one EdgeRouter 4. `tests/live/run apply` passed there for 3.0.0, with ansible-core
  2.22: it commits, confirms, saves and removes one `edgeos_static_host`. No other model was tried.
- **Not tested on a router:** `edgeos_bgp` and `edgeos_policy_prefix_list`. Their options come from the command
  templates of EdgeOS v3.0.0. The modules for site-to-site VPN, SNMP v3, sFlow, the advanced queue and
  PPPoE were only loaded in check mode, never committed. The rollback was not triggered with 3.0.0.

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).
