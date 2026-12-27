# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import os
import stat

import pytest
import yaml

from ansible import constants as C
from ansible.errors import AnsibleActionFail
from ansible.plugins.action.normal import ActionModule as NormalAction
from ansible_collections.lemchenet.edgeos.plugins.action import edgeos_objects
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.objects import OBJECTS


class Task(object):
    def __init__(self, action, args):
        self.action = 'lemchenet.edgeos.' + action
        self.args = args


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.setattr(C, 'DEFAULT_LOCAL_TMP', str(tmp_path))
    monkeypatch.setattr(NormalAction, 'run', lambda self, tmp, task_vars: dict(sent=self._task.args))

    def run(action, host='router', **args):
        plugin = object.__new__(edgeos_objects.ActionModule)
        plugin._task = Task(action, args)
        return plugin.run(task_vars=dict(inventory_hostname=host))
    return run


def test_staged_objects_arrive_in_order(run):
    result = run('edgeos_firewall_group_address', name='B', address=['192.0.2.1'], stage=True)
    assert result == dict(changed=False, staged=True)
    run('edgeos_ssh', port=22, stage=True)
    run('edgeos_firewall_group_address', name='A', address=['192.0.2.2'], description=None, stage=True, state='present')
    for dummy in range(2):  # once in check mode, once to commit
        sent = run('edgeos_objects', staged=True, confirm_timeout=10)['sent']
        assert sent['confirm_timeout'] == 10
        assert sent['objects'] == dict(ssh=[dict(port=22)], firewall_group_address=[
            dict(name='B', address=['192.0.2.1']), dict(name='A', address=['192.0.2.2'])])


def test_hosts_are_apart(run):
    run('edgeos_ssh', port=22, stage=True)
    with pytest.raises(AnsibleActionFail, match='no task before this one'):
        run('edgeos_objects', host='other', staged=True)


def test_without_stage_nothing_changes(run):
    assert run('edgeos_ssh', port=22) == dict(sent=dict(port=22))
    objects = dict(ssh=[dict(port=22)])
    assert run('edgeos_objects', objects=objects) == dict(sent=dict(objects=objects))


@pytest.mark.parametrize('args, message', [
    (dict(name='A', state='absent'), 'absent cannot be staged'),
    (dict(name='A', commit=False), 'commit belongs to'),
    (dict(name='A', adress=[]), 'adress'),
    (dict(address=['192.0.2.1']), 'name'),
])
def test_refused_at_the_task_that_has_it(run, args, message):
    with pytest.raises(AnsibleActionFail, match=message):
        run('edgeos_firewall_group_address', stage=True, **args)
    with pytest.raises(AnsibleActionFail, match='no task before this one'):
        run('edgeos_objects', staged=True)


def test_secrets_stay_out_of_results_and_errors(run, tmp_path):
    login = dict(encrypted_password='hush')
    assert 'hush' not in str(run('edgeos_login_user', name='carol', authentication=login, stage=True))
    with pytest.raises(AnsibleActionFail) as error:
        run('edgeos_login_user', name='dave', level='hush', authentication=login, stage=True)
    assert 'hush' not in str(error.value)
    found = [os.path.join(path, name) for path, dummy, names in os.walk(str(tmp_path)) for name in names]
    assert len(found) == 1 and stat.S_IMODE(os.stat(found[0]).st_mode) == 0o600


def test_every_type_has_the_plugin_and_is_in_the_group():
    here = os.path.dirname(edgeos_objects.__file__)
    root = os.path.dirname(os.path.dirname(here))
    with open(os.path.join(root, 'meta', 'runtime.yml')) as handle:
        runtime = yaml.safe_load(handle)
    names = set('edgeos_' + name for name in OBJECTS)
    assert set(runtime['action_groups']['objects']) == names
    assert names | set(['edgeos_objects', 'edgeos_config']) == set(name[:-3] for name in os.listdir(here) if name.endswith('.py'))
