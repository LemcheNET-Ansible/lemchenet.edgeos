#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = r'''
---
module: edgeos_declare
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Declare parts of the EdgeOS configuration
version_added: "1.1.0"
description:
  - Makes the parts of the configuration named in O(replace) equal to O(config). The module computes the
    C(set) and C(delete) commands; anything on the device under those paths that is not declared is deleted.
  - O(present) and O(absent) add and remove single items, such as one group member, without owning
    what is around them.
  - The configuration outside O(replace), O(present) and O(absent) is never touched.
  - For configuration that has a module of its own, such as M(lemchenet.edgeos.edgeos_firewall_ruleset), use that.
notes:
  - Replacing a whole top-level node such as C(interfaces), C(service) or C(system) deletes everything
    under it that you did not declare, including C(hw-id) lines, logins and SSH. Own narrow paths.
  - A C(plaintext-password) is hashed by the device, so it differs on every run; declare
    C(encrypted-password) instead.
  - The order of values in a list is not managed. A value already on the device keeps its place.
  - Values holding a single quote, a question mark or a control character are refused.
options:
  config:
    description:
      - The declared configuration, nested as EdgeOS configuration paths. A dictionary holds child
        nodes, a list several values and a string or number one value. An empty dictionary is a node
        without a value, such as C(disable).
      - Everything in it must lie under a path in O(replace).
    type: dict
    default: {}
  replace:
    description:
      - Paths the declaration owns, such as C(firewall name WAN_IN). Each must be declared in O(config).
    type: list
    elements: str
    default: []
  present:
    description:
      - Paths that must exist, value included, such as
        C(firewall group address-group BLOCKED address 203.0.113.5). Quote a value that holds spaces.
    type: list
    elements: str
    default: []
  absent:
    description:
      - Paths that must not exist.
    type: list
    elements: str
    default: []
  state:
    description:
      - V(replaced) applies the declaration.
      - V(gathered) changes nothing and returns the device's content at the O(replace) paths, ready to
        use as O(config).
    type: str
    choices: [replaced, gathered]
    default: replaced
extends_documentation_fragment:
  - lemchenet.edgeos.commit
'''

EXAMPLES = r'''
- name: Own one firewall group and one rule set
  lemchenet.edgeos.edgeos_declare:
    replace:
      - firewall group address-group HOST_WAF
      - firewall name DMZ_OUT
    config:
      firewall:
        group:
          address-group:
            HOST_WAF:
              address: 192.0.2.10
        name:
          DMZ_OUT:
            default-action: drop
            rule:
              10:
                action: accept
                state:
                  established: enable
                  related: enable
    confirm_timeout: 10
  register: router

- name: Keep it
  lemchenet.edgeos.edgeos_confirm:
  when: router.confirm_pending | default(false)

- name: Add and remove group members
  lemchenet.edgeos.edgeos_declare:
    present:
      - firewall group address-group BLOCKED address 203.0.113.5
    absent:
      - firewall group address-group BLOCKED address 198.51.100.7
    save: true

- name: Remove UPnP
  lemchenet.edgeos.edgeos_declare:
    absent:
      - service upnp2

- name: Read what is there now, to start a declaration from
  lemchenet.edgeos.edgeos_declare:
    state: gathered
    replace:
      - firewall group
  register: current
'''

RETURN = r'''
commands:
  description: The C(set) and C(delete) commands computed from the declaration.
  returned: when O(state=replaced)
  type: list
  elements: str
compare:
  description: The device's C(compare) output for the change.
  returned: when the session held a change
  type: str
gathered:
  description: The device's content at the O(replace) paths, in the form O(config) takes.
  returned: when O(state=gathered)
  type: dict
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
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import tree
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.declare import (
    MUTUALLY_EXCLUSIVE, apply, commit_spec, running_tree)


def split_paths(module, name):
    try:
        paths = [tuple(shlex.split(to_native(path))) for path in module.params[name]]
    except ValueError as exc:
        module.fail_json(msg='%s: %s' % (name, to_native(exc)))
    if not all(paths):
        module.fail_json(msg='%s: a path must not be empty' % name)
    return paths


def gather(running, paths):
    found = {}
    for path in paths:
        sub = tree.get_path(running, path)
        if sub is None:
            continue
        tree.add_path(found, path)
        target = tree.get_path(found, path)
        target.update(sub)
    return tree.to_data(found)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            commit_spec(),
            config=dict(type='dict', default={}),
            replace=dict(type='list', elements='str', default=[]),
            present=dict(type='list', elements='str', default=[]),
            absent=dict(type='list', elements='str', default=[]),
            state=dict(default='replaced', choices=['replaced', 'gathered']),
        ),
        mutually_exclusive=MUTUALLY_EXCLUSIVE,
        supports_check_mode=True,
    )
    replace = split_paths(module, 'replace')
    present = split_paths(module, 'present')
    absent = split_paths(module, 'absent')
    running = running_tree(module)

    result = dict(changed=False)
    if module.params['state'] == 'gathered':
        result['gathered'] = gather(running, replace)
    else:
        try:
            commands = tree.diff(running, tree.from_data(module.params['config']), replace, absent, present)
        except ValueError as exc:
            module.fail_json(msg=to_native(exc))
        apply(module, commands, result)
    module.exit_json(**result)


if __name__ == '__main__':
    main()
