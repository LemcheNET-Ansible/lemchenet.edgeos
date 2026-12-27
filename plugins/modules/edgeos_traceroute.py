#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = r'''
---
module: edgeos_traceroute
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Trace a network path from an EdgeOS device
version_added: 2.0.0
description:
  - Runs a traceroute on the device and returns the hops.
options:
  dest:
    description:
      - Host name or address to trace the path to.
    type: str
    required: true
  family:
    description:
      - V(ipv6) uses C(traceroute6).
    type: str
    choices:
      - ipv4
      - ipv6
    default: ipv4
  max_hops:
    description:
      - Stop after this many hops, 1 to 30.
    type: int
    default: 15
  probes:
    description:
      - Probes for each hop, 1 to 3. A hop that does not answer takes one second for each probe.
    type: int
    default: 1
notes:
  - Requires C(connection=ansible.netcommon.network_cli).
  - The longest run is O(max_hops) times O(probes) seconds. Keep it below the command timeout of the connection.
'''

EXAMPLES = r'''
- name: Trace the path to a server
  lemchenet.edgeos.edgeos_traceroute:
    dest: 192.0.2.3
  register: path
'''

RETURN = r'''
hops:
  description: The hops, each with C(hop), C(address) (none without an answer) and C(rtt) in milliseconds.
  returned: always
  type: list
  elements: dict
stdout:
  description: The output of the command.
  returned: always
  type: str
'''

from ansible.module_utils.common.text.converters import to_native
from ansible.module_utils.basic import AnsibleModule
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import operational
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.edgeos import run_commands


def main():
    module = AnsibleModule(
        argument_spec=dict(
            dest=dict(required=True),
            family=dict(default='ipv4', choices=['ipv4', 'ipv6']),
            max_hops=dict(type='int', default=15),
            probes=dict(type='int', default=1),
        ),
        supports_check_mode=True,
    )
    params = module.params
    if not 1 <= params['max_hops'] <= 30 or not 1 <= params['probes'] <= 3:
        module.fail_json(msg='max_hops must be 1 to 30 and probes 1 to 3')
    try:
        dest = operational.host(params['dest'])
    except ValueError as exc:
        module.fail_json(msg=to_native(exc))
    program = '/usr/bin/traceroute' if params['family'] == 'ipv4' else '/usr/bin/traceroute6'
    text = to_native(run_commands(module, '%s -n -w 1 -q %d -m %d %s' % (
        program, params['probes'], params['max_hops'], dest))[0])
    hops = operational.parse_traceroute(text)
    if not hops:
        module.fail_json(msg='traceroute gave no result: %s' % text.strip(), stdout=text)
    module.exit_json(changed=False, hops=hops, stdout=text)


if __name__ == '__main__':
    main()
