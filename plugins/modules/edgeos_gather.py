#!/usr/bin/python
# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = r'''
---
module: edgeos_gather
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
short_description: Read the EdgeOS configuration as options of the declarative modules
version_added: 2.0.0
description:
  - Returns every object on the device in the options of its module, so that it can be written to YAML and declared
    back without a change.
  - Secrets are not returned. Their places are listed in RV(ignore:secrets).
options:
  types:
    description:
      - The types to return, named as the modules without V(edgeos_), such as V(firewall_ruleset). All types by default.
    type: list
    elements: str
notes:
  - Requires C(connection=ansible.netcommon.network_cli).
'''

EXAMPLES = r'''
- name: Read the rule sets
  lemchenet.edgeos.edgeos_gather:
    types: [firewall_ruleset]
  register: router

- name: Write them to a file
  ansible.builtin.copy:
    content: "{{ router.objects.firewall_ruleset | to_nice_yaml(indent=2) }}"
    dest: rulesets.yml
    mode: "0600"
  delegate_to: localhost
'''

RETURN = r'''
objects:
  description: For each type a list of objects, each with the options of its module.
  returned: always
  type: dict
uncovered:
  description: Configuration that no module has an option for, as C(set) commands with the secrets masked.
  returned: always
  type: list
  elements: str
secrets:
  description: The paths of the secrets that were left out.
  returned: always
  type: list
  elements: str
'''

from ansible.module_utils.common.text.converters import to_native
from ansible.module_utils.basic import AnsibleModule
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import tree
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.edgeos import get_config
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.fields import MASK
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.obj import gather_all
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.objects import OBJECTS


def main():
    module = AnsibleModule(argument_spec=dict(types=dict(type='list', elements='str')), supports_check_mode=True)
    wanted = module.params['types']
    unknown = [name for name in wanted or [] if name not in OBJECTS]
    if unknown:
        module.fail_json(msg='unknown types: %s. Known: %s' % (', '.join(unknown), ', '.join(sorted(OBJECTS))))
    try:
        found, rest, ctx = gather_all(OBJECTS, tree.parse_commands(get_config(module)), wanted)
    except ValueError as exc:
        module.fail_json(msg=to_native(exc))
    module.exit_json(changed=False, objects=found,
                     uncovered=['set ' + ' '.join(
                         MASK if word in ctx.secrets else tree.quote(word) for word in path) for path in tree.leaf_paths(rest)],
                     secrets=[' '.join(path) for path in ctx.secret_paths])


if __name__ == '__main__':
    main()
