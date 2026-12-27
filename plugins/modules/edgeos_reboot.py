#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = r'''
---
module: edgeos_reboot
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Reboot EdgeOS, now or later, or cancel a planned reboot
version_added: 2.0.0
description:
  - Reboots the device, plans a reboot, or cancels a planned one.
  - The device starts with its saved configuration, so changes that are not saved are lost.
options:
  state:
    description:
      - V(now) reboots at once, and does not wait for the device to come back.
      - V(scheduled) plans a reboot for the time in O(at).
      - V(cancelled) cancels a planned reboot. It does not touch the reboot of a commit-confirm, for which there is
        M(lemchenet.edgeos.edgeos_confirm).
    type: str
    required: true
    choices:
      - now
      - scheduled
      - cancelled
  at:
    description:
      - The next time the clock of the device shows this, as C(HH:MM), V(midnight) or V(noon). Quote it in YAML.
    type: str
notes:
  - Requires C(connection=ansible.netcommon.network_cli).
  - In check mode nothing is rebooted, planned or cancelled.
'''

EXAMPLES = r'''
- name: Reboot tonight
  lemchenet.edgeos.edgeos_reboot:
    state: scheduled
    at: "03:30"

- name: Do not reboot after all
  lemchenet.edgeos.edgeos_reboot:
    state: cancelled

- name: Reboot now
  lemchenet.edgeos.edgeos_reboot:
    state: now

- name: Wait for the router
  ansible.builtin.wait_for_connection:
    delay: 60
    timeout: 600
'''

RETURN = r'''
scheduled:
  description: The time a reboot is planned for, as the device shows it.
  returned: when a reboot is planned
  type: str
'''

import re

from ansible.module_utils.common.text.converters import to_native, to_text
from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import ConnectionError
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import operational
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.edgeos import (
    get_connection, run_commands)


def planned(module):
    return operational.parse_reboot(to_native(run_commands(module, 'show reboot')[0]))['at']


def main():
    module = AnsibleModule(
        argument_spec=dict(
            state=dict(required=True, choices=['now', 'scheduled', 'cancelled']),
            at=dict(),
        ),
        required_if=[('state', 'scheduled', ['at'])],
        supports_check_mode=True,
    )
    state, time = module.params['state'], module.params['at']
    if state == 'scheduled' and not re.match(r'^(([01]?[0-9]|2[0-3]):[0-5][0-9]|midnight|noon)\Z', time):
        module.fail_json(msg='at must be HH:MM, midnight or noon')

    if state == 'now':
        if not module.check_mode:
            try:
                # No prompt comes back: the device goes down.
                get_connection(module).get('reboot now', sendonly=True)
            except ConnectionError as exc:
                module.fail_json(msg=to_text(exc))
        module.exit_json(changed=True)

    before = planned(module)
    if state == 'cancelled':
        if before and not module.check_mode:
            run_commands(module, 'reboot cancel')
            if planned(module):
                module.fail_json(msg='the reboot is still planned')
        module.exit_json(changed=bool(before))

    if before:
        # The next time the clock shows O(at) is within a day, so the same time of day is the same reboot.
        clock = {'midnight': '00:00', 'noon': '12:00'}.get(time, time.zfill(5))
        if ' %s:' % clock in ' ' + before:
            module.exit_json(changed=False, scheduled=before)
        module.fail_json(msg='a reboot is already planned for %s: cancel it first' % before)
    if module.check_mode:
        module.exit_json(changed=True)
    run_commands(module, dict(command='reboot at ' + time, prompt=r'\[confirm\]', answer='y'))
    after = planned(module)
    if not after:
        module.fail_json(msg='the device did not plan the reboot')
    module.exit_json(changed=True, scheduled=after)


if __name__ == '__main__':
    main()
