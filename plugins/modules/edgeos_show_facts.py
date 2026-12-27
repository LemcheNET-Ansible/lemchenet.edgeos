#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = r'''
---
module: edgeos_show_facts
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Gather facts from show commands on EdgeOS
version_added: 2.0.0
description:
  - Runs operational C(show) commands and returns their output as facts.
  - These are also returned as structured data - V(arp), V(dhcp leases), V(firewall statistics), V(interfaces),
    V(ip route), V(lldp neighbors), V(load-balance status), V(nat translations), V(ntp), V(reboot) and V(version).
options:
  show:
    description:
      - What to show, written as after C(show) on the device.
      - V(configuration), V(tech-support), V(journal) and V(history) are refused, since they can print secrets or not
        end. Use M(lemchenet.edgeos.edgeos_gather) for the configuration.
    type: list
    elements: str
    default:
      - version
      - interfaces
notes:
  - Requires C(connection=ansible.netcommon.network_cli).
'''

EXAMPLES = r'''
- name: Which WAN is in use
  lemchenet.edgeos.edgeos_show_facts:
    show:
      - load-balance status
      - ip route

- name: Show the routes in use
  ansible.builtin.debug:
    msg: "{{ ansible_facts.edgeos_show.ip_route.data | selectattr('fib') }}"
'''

RETURN = r'''
ansible_facts:
  description: The facts.
  returned: always
  type: complex
  contains:
    edgeos_show:
      description:
        - One entry for each command, named as the command with underscores for spaces and hyphens.
        - Each has C(lines), and C(data) for the commands that are returned as structured data.
      returned: always
      type: dict
'''

import re

from ansible.module_utils.common.text.converters import to_native
from ansible.module_utils.basic import AnsibleModule
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import operational
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.edgeos import run_commands


def main():
    module = AnsibleModule(
        argument_spec=dict(show=dict(type='list', elements='str', default=['version', 'interfaces'])),
        supports_check_mode=True,
    )
    wanted = [' '.join(item.split()) for item in module.params['show']]
    try:
        commands = [operational.show_command(item) for item in wanted]
    except ValueError as exc:
        module.fail_json(msg=to_native(exc))
    facts = {}
    for item, command in zip(wanted, commands):
        text = to_native(run_commands(module, command)[0])
        fact = facts[re.sub(r'[^A-Za-z0-9]+', '_', item)] = dict(lines=text.splitlines())
        if item in operational.PARSERS:
            fact['data'] = operational.PARSERS[item](text)
    module.exit_json(changed=False, ansible_facts=dict(edgeos_show=facts))


if __name__ == '__main__':
    main()
