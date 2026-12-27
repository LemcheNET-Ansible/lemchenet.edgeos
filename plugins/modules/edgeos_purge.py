#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = r'''
---
module: edgeos_purge
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Find or remove EdgeOS configuration that is not declared
version_added: 2.0.0
description:
  - Compares the configuration under O(scope) with what the declarative modules of this collection declared
    earlier in the play, and returns what is on the device only.
  - Removes it when O(remove=true).
  - Fails when a result in O(declared) comes from a failed or skipped task, or when nothing is declared under a
    path in O(scope).
  - A rule set that is removed is also removed from the interfaces it is bound to.
options:
  declared:
    description:
      - The registered results of the declarative tasks. Results of a loop can be passed as they are.
    type: list
    elements: dict
    required: true
  scope:
    description:
      - The configuration paths to compare, such as V(firewall name).
    type: list
    elements: str
    required: true
  remove:
    description:
      - Remove what is not declared. Otherwise it is only returned, and the task reports no change.
    type: bool
    default: false
extends_documentation_fragment:
  - lemchenet.edgeos.commit
'''

EXAMPLES = r'''
- name: Declare the port groups
  lemchenet.edgeos.edgeos_firewall_group_port:
    name: "{{ item.name }}"
    port: "{{ item.port }}"
  loop: "{{ port_groups }}"
  register: ports

- name: List the port groups that are not declared
  lemchenet.edgeos.edgeos_purge:
    declared: ["{{ ports }}"]
    scope: [firewall group port-group]
  register: extra

- name: Remove them
  lemchenet.edgeos.edgeos_purge:
    declared: ["{{ ports }}"]
    scope: [firewall group port-group]
    remove: true
    confirm_timeout: 10
'''

RETURN = r'''
undeclared:
  description: The highest nodes that are on the device but not declared, as C(delete) commands.
  returned: always
  type: list
  elements: str
commands:
  description: The commands for the device. Empty without O(remove).
  returned: when O(remove=true)
  type: list
  elements: str
compare:
  description: The device's C(compare) output for the change.
  returned: when the session held a change
  type: str
confirm_pending:
  description: A commit-confirm now waits for M(lemchenet.edgeos.edgeos_confirm).
  returned: when committed with O(confirm_timeout)
  type: bool
confirm_timeout:
  description: Minutes until the rollback reboot.
  returned: when committed with O(confirm_timeout)
  type: int
'''

import shlex

from ansible.module_utils.common.text.converters import to_native
from ansible.module_utils.basic import AnsibleModule
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import purge, tree
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.declare import (
    MUTUALLY_EXCLUSIVE, apply, commit_spec, running_tree)
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.obj import hide_secrets
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.objects import OBJECTS


def main():
    module = AnsibleModule(
        argument_spec=dict(
            commit_spec(),
            declared=dict(type='list', elements='dict', required=True),
            scope=dict(type='list', elements='str', required=True),
            remove=dict(type='bool', default=False),
        ),
        mutually_exclusive=MUTUALLY_EXCLUSIVE,
        supports_check_mode=True,
    )
    running = running_tree(module)
    try:
        declared = tree.parse_commands('\n'.join(purge.collect(module.params['declared'])))
        scopes = [tuple(shlex.split(to_native(path))) for path in module.params['scope']]
        if not scopes or not all(scopes):
            raise ValueError('scope must not be empty')
        paths = purge.in_scope(running, declared, scopes)
        commands = [tree.command('delete', path) for path in paths + purge.bindings(running, OBJECTS, paths)]
    except ValueError as exc:
        module.fail_json(msg=to_native(exc))
    hide_secrets(module, OBJECTS, running, commands)
    result = dict(changed=False, undeclared=commands)
    if module.params['remove']:
        apply(module, commands, result)
    module.exit_json(**result)


if __name__ == '__main__':
    main()
