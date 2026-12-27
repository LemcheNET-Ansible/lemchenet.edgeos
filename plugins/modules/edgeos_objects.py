#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = r'''
---
module: edgeos_objects
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Declare many EdgeOS objects, or the whole configuration, in one commit
version_added: 2.2.0
description:
  - Takes objects of any type in the form that M(lemchenet.edgeos.edgeos_gather) returns, and makes the device match
    them in one commit.
  - Each object has the options of the module for its type, and they mean the same as there.
  - With O(remove_undeclared=true) the objects are the whole configuration, and the rest is removed.
options:
  objects:
    description:
      - For each type a list of objects, each with the options of its module. The types are named as the modules without
        V(edgeos_), such as V(firewall_ruleset).
      - The options for the commit, O(allow_empty) and C(state) belong to this module, not to an object.
      - Required without O(staged).
    type: dict
  staged:
    description:
      - Take the objects that earlier tasks of this run declared with C(stage=true), instead of O(objects).
      - They stay staged until the end of the run, so a task in check mode can come before the one that commits.
    type: bool
    default: false
    version_added: 2.3.0
  remove_undeclared:
    description:
      - Remove everything on the device that is not in O(objects) or under a path in O(ignore), including an option that
        is left out of an object.
      - A secret that is left out of a declared object is never removed.
      - Otherwise it is only returned in RV(undeclared).
    type: bool
    default: false
  ignore:
    description:
      - Configuration paths that are managed elsewhere, such as V(service unms). They are never removed and not returned
        in RV(undeclared). A path that is not on the device is no error.
    type: list
    elements: str
    default: []
  allow_empty:
    description:
      - Accept an empty list in an object, which removes every entry.
    type: bool
    default: false
extends_documentation_fragment:
  - lemchenet.edgeos.commit
'''

EXAMPLES = r'''
- name: A group and the rule set that uses it, in one commit
  lemchenet.edgeos.edgeos_objects:
    objects:
      firewall_group_address:
        - name: OFFICE
          address: [192.0.2.10]
      firewall_ruleset:
        - name: WAN_LOCAL
          default_action: drop
          rules:
            - number: 10
              action: accept
              source:
                address_group: OFFICE
    confirm_timeout: 10

- name: A task per object, and one commit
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

    - name: Commit both
      lemchenet.edgeos.edgeos_objects:
        staged: true
        confirm_timeout: 10

- name: What would change if the files were the whole configuration
  lemchenet.edgeos.edgeos_objects:
    objects: "{{ router }}"
    remove_undeclared: true
    ignore: [service unms]
  check_mode: true
'''

RETURN = r'''
undeclared:
  description: The highest nodes that are on the device but not declared, as C(delete) commands.
  returned: always
  type: list
  elements: str
commands:
  description: The commands for this commit. With O(remove_undeclared) they include the removals.
  returned: always
  type: list
  elements: str
deferred:
  description:
    - Deletions of firewall groups that need a commit of their own, because EdgeOS fails halfway if rule sets change in
      the same one. Run the task again after this change is confirmed.
  returned: always
  type: list
  elements: str
  version_added: 2.4.0
unsaved:
  description: Where the running configuration differs from the saved one.
  returned: with O(require_saved), when there is something to change
  type: list
  elements: str
  version_added: 2.4.0
half_applied:
  description: The commit failed, and part of it is active on the device.
  returned: when the commit failed
  type: bool
  version_added: 2.4.0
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
from ansible.module_utils.common.arg_spec import ArgumentSpecValidator
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import tree
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.declare import (
    MUTUALLY_EXCLUSIVE, apply, commit_spec, running_tree)
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.fields import Context
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.obj import (
    groups_last, hide_secrets, object_spec, present_all)
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.objects import OBJECTS


def validated(objects, secrets):
    """(label, Object, options) of every object in the order of OBJECTS. Adds the secrets among the options to secrets
    before anything about them can be in an error."""
    unknown = sorted(set(objects) - set(OBJECTS))
    if unknown:
        raise ValueError('unknown types: %s. Known: %s' % (', '.join(unknown), ', '.join(sorted(OBJECTS))))
    items = []
    for kind, obj in OBJECTS.items():
        found = objects.get(kind)
        if found is None:
            continue
        if not isinstance(found, list) or not all(isinstance(values, dict) for values in found):
            raise ValueError('%s: must be a list of objects' % kind)
        if len(found) > 1 and not obj.keys:
            raise ValueError('%s: there is only one on a device' % kind)
        spec = object_spec(obj)
        for values in found:
            label = ' '.join([kind] + [to_native(values[key]) for key in obj.keys if key in values])
            result = ArgumentSpecValidator(spec).validate(values)
            secrets.update(result._no_log_values)
            if result.error_messages:
                raise ValueError('%s: %s' % (label, '; '.join(result.error_messages)))
            items.append((label, obj, result.validated_parameters))
    return items


def main():
    module = AnsibleModule(
        argument_spec=dict(
            commit_spec(),
            objects=dict(type='dict'),
            staged=dict(type='bool', default=False),
            remove_undeclared=dict(type='bool', default=False),
            ignore=dict(type='list', elements='str', default=[]),
            allow_empty=dict(type='bool', default=False),
        ),
        mutually_exclusive=MUTUALLY_EXCLUSIVE,
        required_one_of=[('objects', 'staged')],
        supports_check_mode=True,
        no_log=True,  # Only the log on the host that runs this: which options are secrets is known after validation.
    )
    ctx = Context(module.params['allow_empty'])
    try:
        items = validated(module.params['objects'] or {}, module.no_log_values)
        if not items:
            raise ValueError('objects is empty')
        ignore = [tuple(shlex.split(to_native(path))) for path in module.params['ignore']]
        if not all(ignore):
            raise ValueError('a path in ignore is empty')
        running = running_tree(module)
        commands, extra = present_all(running, items, ctx, ignore, module.params['remove_undeclared'])
        undeclared = [tree.command('delete', path) for path in extra]
    except ValueError as exc:
        module.fail_json(msg=to_native(exc))
    hide_secrets(module, OBJECTS, running, commands + undeclared)
    if not module.params['commit'] and any(secret in line for secret in module.no_log_values if secret for line in commands):
        module.fail_json(msg='the commands hold a secret, which Ansible masks in results: '
                             'this change cannot be combined with commit=false')
    commands, deferred = groups_last(commands)
    result = dict(changed=False, undeclared=undeclared, deferred=deferred)
    apply(module, commands, result)
    module.exit_json(**result)


if __name__ == '__main__':
    main()
