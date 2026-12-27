#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) 2026 LemcheNET Ansible
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = '''
---
module: edgeos_confirm
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Confirm a pending EdgeOS commit-confirm, and save
version_added: 1.0.0
description:
  - Keeps a change committed by M(lemchenet.edgeos.edgeos_config) with C(confirm_timeout) (EdgeOS
    C(commit-confirm)) by running C(confirm), which cancels the scheduled rollback reboot, and then
    C(save), so the change survives a reboot.
  - "This is a network module and requires the C(connection: network_cli) in order
    to work properly."
notes:
  - Run your checks between M(lemchenet.edgeos.edgeos_config) and this module; if they fail, don't
    run it, and the device reboots into its saved configuration when the timeout runs out.
options:
  save:
    description:
      - Run C(save) after C(confirm).
    type: bool
    default: true
  missing_ok:
    description:
      - Succeed without a change when no commit-confirm is pending. By default that fails, because a
        missing rollback usually means the device already rebooted and the change is gone.
    type: bool
    default: false
'''

EXAMPLES = """
- name: Commit with a 10-minute rollback
  lemchenet.edgeos.edgeos_config:
    src: config.sh
    confirm_timeout: 10
  register: router

- name: Checks
  ansible.builtin.command: ./verify.sh
  delegate_to: localhost
  changed_when: false

- name: Keep the change
  lemchenet.edgeos.edgeos_confirm:
  when: router.confirm_pending | default(false)
"""

RETURN = """
confirmed:
  description: A pending commit-confirm was confirmed
  returned: always
  type: bool
saved:
  description: The active configuration was saved
  returned: always
  type: bool
"""

from ansible.module_utils.common.text.converters import to_text
from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.connection import ConnectionError
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.edgeos import (
    confirm_pending, get_connection)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            save=dict(type='bool', default=True),
            missing_ok=dict(type='bool', default=False),
        ),
        supports_check_mode=True,
    )
    result = dict(changed=False, confirmed=False, saved=False)

    if not confirm_pending(module):
        if module.params['missing_ok']:
            module.exit_json(**result)
        module.fail_json(msg='no commit-confirm is pending: nothing to confirm (did the device already roll back?)', **result)

    result['changed'] = True
    if module.check_mode:
        module.exit_json(**result)

    connection = get_connection(module)
    try:
        connection.get('configure')
        connection.confirm()
        result['confirmed'] = not connection.confirm_pending()
        if not result['confirmed']:
            module.fail_json(msg='confirm ran but the rollback reboot is still scheduled', **result)
        if module.params['save']:
            connection.get('save')
            result['saved'] = True
    except ConnectionError as exc:
        module.fail_json(msg=to_text(exc), **result)
    finally:
        try:
            connection.get('exit')
        except ConnectionError:
            pass

    module.exit_json(**result)


if __name__ == '__main__':
    main()
