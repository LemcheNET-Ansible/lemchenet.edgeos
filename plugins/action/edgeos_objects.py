# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""stage=true and staged=true: several tasks, one commit.

The other plugins here with the name of an object type are links to this one (tools/generate-modules). With stage=true the object is only
checked and kept in a file, without contacting the device. edgeos_objects with staged=true picks the files up. They are
in the temporary directory of this ansible-playbook run, which Ansible makes for this user only and removes at the end.
"""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json
import os
import re

from ansible import constants as C
from ansible.errors import AnsibleActionFail
from ansible.module_utils.common.arg_spec import ArgumentSpecValidator
from ansible.module_utils.common.parameters import remove_values
from ansible.module_utils.parsing.convert_bool import boolean
from ansible.parsing.ajson import AnsibleJSONEncoder
from ansible.plugins.action.normal import ActionModule as NormalAction
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.obj import object_spec
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.objects import OBJECTS


def stage_dir(host):
    return os.path.join(C.DEFAULT_LOCAL_TMP, 'edgeos-stage', re.sub(r'[^A-Za-z0-9_.-]', '_', host).lstrip('.') or '_')


def put(host, kind, values):
    where = stage_dir(host)
    os.makedirs(where, mode=0o700, exist_ok=True)
    path = os.path.join(where, '%06d.json' % len(os.listdir(where)))
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as handle:
        json.dump([kind, values], handle, cls=AnsibleJSONEncoder)


def staged(host):
    """{type: [options]} in the order of the tasks."""
    where, objects = stage_dir(host), {}
    for name in sorted(os.listdir(where)) if os.path.isdir(where) else ():
        with open(os.path.join(where, name)) as handle:
            kind, values = json.load(handle)
        objects.setdefault(kind, []).append(values)
    return objects


def checked(kind, args):
    """The options of the object. Errors come here, at the task that has them, and never show a secret."""
    values = dict((name, value) for name, value in args.items() if name != 'stage' and value is not None)
    if values.get('state') == 'absent':
        raise AnsibleActionFail('stage: state=absent cannot be staged. Leave the object out, and let edgeos_objects '
                                'remove it with remove_undeclared')
    values.pop('state', None)
    spec = object_spec(OBJECTS[kind])
    other = sorted(set(values) & set(OBJECTS[kind].argument_spec()) - set(spec))
    if other:
        raise AnsibleActionFail('stage: %s belongs to the edgeos_objects task that commits' % ', '.join(other))
    result = ArgumentSpecValidator(spec).validate(values)
    if result.error_messages:
        raise AnsibleActionFail(remove_values('; '.join(result.error_messages), result._no_log_values))
    return values


class ActionModule(NormalAction):

    def run(self, tmp=None, task_vars=None):
        name, host = self._task.action.split('.')[-1], task_vars['inventory_hostname']
        args = self._task.args
        if name == 'edgeos_objects':
            if boolean(args.get('staged') or False):
                if args.get('objects'):
                    raise AnsibleActionFail('staged and objects cannot be used together')
                objects = staged(host)
                if not objects:
                    raise AnsibleActionFail('staged: no task before this one staged an object for %s' % host)
                self._task.args = dict(args, objects=objects)
        elif boolean(args.get('stage') or False):
            put(host, name[len('edgeos_'):], checked(name[len('edgeos_'):], args))
            return dict(changed=False, staged=True)
        return super(ActionModule, self).run(tmp, task_vars)
