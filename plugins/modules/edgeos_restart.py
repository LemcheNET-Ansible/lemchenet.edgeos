#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = r'''
---
module: edgeos_restart
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Restart a service on EdgeOS
version_added: 2.0.0
description:
  - Runs the operational command C(restart). It always restarts, so use it in a handler.
options:
  service:
    description:
      - The service. V(vpn) drops the IPsec tunnels, and V(vrrp) can move the virtual addresses.
    type: str
    required: true
    choices:
      - dhcpv6 relay-agent
      - dhcpv6 server
      - flow-accounting
      - igmp-proxy
      - task-scheduler
      - vpn
      - vrrp
      - webproxy
notes:
  - Requires C(connection=ansible.netcommon.network_cli).
  - In check mode nothing is restarted, and the task reports a change.
'''

EXAMPLES = r'''
- name: Restart the web proxy
  lemchenet.edgeos.edgeos_restart:
    service: webproxy
'''

RETURN = r'''
stdout:
  description: The output of the command.
  returned: when not in check mode
  type: str
'''

from ansible.module_utils.common.text.converters import to_native
from ansible.module_utils.basic import AnsibleModule
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.edgeos import run_commands


def main():
    module = AnsibleModule(
        argument_spec=dict(service=dict(required=True, choices=[
            'dhcpv6 relay-agent', 'dhcpv6 server', 'flow-accounting', 'igmp-proxy', 'task-scheduler', 'vpn', 'vrrp',
            'webproxy'])),
        supports_check_mode=True,
    )
    if module.check_mode:
        module.exit_json(changed=True)
    text = to_native(run_commands(module, 'restart ' + module.params['service'])[0])
    if 'not configured' in text:
        module.fail_json(msg=text.strip(), stdout=text)
    module.exit_json(changed=True, stdout=text)


if __name__ == '__main__':
    main()
