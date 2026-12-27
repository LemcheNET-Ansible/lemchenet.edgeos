#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = r'''
---
module: edgeos_ping
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Ping from an EdgeOS device
version_added: 2.0.0
description:
  - Sends pings from the device and returns the loss and round-trip times.
options:
  dest:
    description:
      - Host name or address to ping.
    type: str
    required: true
  family:
    description:
      - V(ipv6) uses C(ping6).
    type: str
    choices:
      - ipv4
      - ipv6
    default: ipv4
  count:
    description:
      - Number of pings, 1 to 100. One is sent each second, so keep this below the command timeout of the connection.
    type: int
    default: 5
  source:
    description:
      - Interface or address to send from.
    type: str
  size:
    description:
      - Bytes of data in each packet.
    type: int
  state:
    description:
      - V(present) fails when no reply comes back, V(absent) fails when one does.
    type: str
    choices:
      - present
      - absent
    default: present
notes:
  - Requires C(connection=ansible.netcommon.network_cli).
'''

EXAMPLES = r'''
- name: The router reaches the DNS server
  lemchenet.edgeos.edgeos_ping:
    dest: 192.0.2.3

- name: It does not reach this network
  lemchenet.edgeos.edgeos_ping:
    dest: 198.51.100.1
    source: eth0
    count: 2
    state: absent
'''

RETURN = r'''
sent:
  description: Packets sent.
  returned: always
  type: int
received:
  description: Replies.
  returned: always
  type: int
loss_percent:
  description: Loss in percent.
  returned: always
  type: float
rtt:
  description: Round-trip times in milliseconds, as C(min), C(avg) and C(max).
  returned: when a reply came back
  type: dict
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
            count=dict(type='int', default=5),
            source=dict(),
            size=dict(type='int'),
            state=dict(default='present', choices=['present', 'absent']),
        ),
        supports_check_mode=True,
    )
    params = module.params
    if not 1 <= params['count'] <= 100:
        module.fail_json(msg='count must be 1 to 100')
    if params['size'] is not None and not 0 <= params['size'] <= 65507:
        module.fail_json(msg='size must be 0 to 65507')
    # The operational command "ping" has no count and never ends, so this is the program behind it.
    command = ['/bin/ping' if params['family'] == 'ipv4' else '/bin/ping6', '-c', str(params['count']), '-W', '1']
    try:
        if params['source']:
            command += ['-I', operational.host(params['source'])]
        if params['size'] is not None:
            command += ['-s', str(params['size'])]
        command.append(operational.host(params['dest']))
    except ValueError as exc:
        module.fail_json(msg=to_native(exc))
    text = to_native(run_commands(module, ' '.join(command))[0])
    found = operational.parse_ping(text)
    if not found:
        module.fail_json(msg='ping gave no result: %s' % text.strip(), stdout=text)
    if bool(found['received']) != (params['state'] == 'present'):
        module.fail_json(msg='%s %s' % (params['dest'], 'answers' if found['received'] else 'does not answer'),
                         stdout=text, **found)
    module.exit_json(changed=False, stdout=text, **found)


if __name__ == '__main__':
    main()
