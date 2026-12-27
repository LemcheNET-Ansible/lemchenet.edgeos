# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import copy
import shlex

import pytest

from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import tree
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.fields import Context
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.obj import (
    gather_all, groups_last, present_all)
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.objects import OBJECTS
from ansible_collections.lemchenet.edgeos.plugins.modules.edgeos_objects import validated

CONFIG = """
set firewall group address-group OFFICE address 192.0.2.10
set firewall group address-group OFFICE description 'The office'
set firewall name WAN_IN default-action drop
set firewall name WAN_IN rule 10 action accept
set firewall name WAN_IN rule 10 source group address-group OFFICE
set firewall name OLD default-action accept
set interfaces ethernet eth0 address 192.0.2.1/24
set interfaces ethernet eth0 firewall in name WAN_IN
set interfaces ethernet eth0 firewall local name OLD
set service unms connection wss://uisp+hush2
set system login user alice authentication encrypted-password hush
set system login user alice level admin
set system login user bob authentication encrypted-password hush4
"""
UNMS = [('service', 'unms')]


def running():
    return tree.parse_commands(CONFIG)


def gathered():
    return copy.deepcopy(gather_all(OBJECTS, running())[0])


def run(objects, ignore=(), remove=False, config=None, allow_empty=False):
    items = validated(objects, set())
    commands, extra = present_all(running() if config is None else config, items, Context(allow_empty), ignore, remove)
    return commands, [' '.join(path) for path in extra]


def after(commands):
    """The configuration after the commands, as the device would have it."""
    config = running()
    for line in commands:
        words = shlex.split(line)
        path = tuple(words[1:])
        if words[0] == 'delete':
            del tree.get_path(config, path[:-1])[path[-1]]
        else:
            tree.add_path(config, path)
    return config


def test_what_was_gathered_changes_nothing():
    assert run(gathered(), UNMS, True) == ([], [])


def test_ignore_keeps_what_is_managed_elsewhere():
    assert run(gathered())[1] == ['service']
    assert run(gathered(), UNMS, True) == ([], [])


def test_undeclared_objects_and_options_are_only_removed_on_request():
    objects = gathered()
    del objects['firewall_group_address'][0]['description']
    objects['login_user'] = [user for user in objects['login_user'] if user['name'] == 'alice']
    extra = ['firewall group address-group OFFICE description', 'system login user bob']
    assert run(objects, UNMS) == ([], extra)
    assert run(objects, UNMS, True) == (['delete ' + path for path in extra], extra)


def test_removed_rule_set_leaves_its_interface():
    objects = gathered()
    objects['firewall_ruleset'] = [item for item in objects['firewall_ruleset'] if item['name'] == 'WAN_IN']
    commands, extra = run(objects, UNMS, True)
    assert commands == ['delete firewall name OLD', 'delete interfaces ethernet eth0 firewall local']
    assert run(objects, UNMS, True, after(commands)) == ([], [])


def test_objects_that_need_each_other():
    objects = gathered()
    objects['interface_pppoe'] = [dict(interface='eth0', unit=0, user_id='x')]
    objects['firewall_ruleset'].append(dict(name='NEW', default_action='drop', interfaces=[
        dict(interface='pppoe0', direction='in')]))
    commands, dummy = run(objects, UNMS, True)
    assert 'set interfaces ethernet eth0 pppoe 0 firewall in name NEW' in commands
    assert run(objects, UNMS, True, after(commands)) == ([], [])


def test_moved_binding_leaves_nothing_behind():
    objects = gathered()
    for item in objects['firewall_ruleset']:
        if item['name'] == 'OLD':
            item['interfaces'] = [dict(interface='eth0', direction='out')]
    commands, dummy = run(objects, UNMS, True)
    assert commands == ['delete interfaces ethernet eth0 firewall local',
                        'set interfaces ethernet eth0 firewall out name OLD']


@pytest.mark.parametrize('objects, message', [
    (dict(firewall_rulesets=[]), 'unknown types: firewall_rulesets'),
    (dict(ssh=dict(port=22)), 'ssh: must be a list'),
    (dict(ssh=[dict(port=22), dict(port=23)]), 'ssh: there is only one'),
    (dict(firewall_ruleset=[dict(name='WAN_IN', defaultaction='drop')]), 'firewall_ruleset WAN_IN: .*defaultaction'),
    (dict(firewall_ruleset=[dict(name='WAN_IN', state='absent')]), 'firewall_ruleset WAN_IN: .*state'),
    (dict(firewall_ruleset=[dict(name='WAN_IN'), dict(name='WAN_IN')]), 'firewall_ruleset WAN_IN: declared twice'),
    (dict(firewall_group_address=[dict(name='OFFICE', address=[])]), 'firewall_group_address OFFICE: .*empty'),
])
def test_refused(objects, message):
    with pytest.raises(ValueError, match=message):
        run(objects)


def test_secrets_are_known_before_an_error():
    secrets = set()
    with pytest.raises(ValueError, match='wrong'):
        validated(dict(login_user=[dict(name='carol', wrong=1, authentication=dict(encrypted_password='hush5'))]), secrets)
    assert 'hush5' in secrets


def test_deleted_groups_wait_for_a_commit_of_their_own():
    objects = gathered()
    objects['firewall_group_address'] = []
    objects['firewall_ruleset'][0]['rules'][0].pop('source')
    del objects['firewall_group_address']
    commands = run(objects, UNMS, True)[0]
    group = 'delete firewall group address-group OFFICE'
    now, later = groups_last(commands)
    assert later and all(line.startswith('delete firewall group') for line in later)
    assert now and not any(line.startswith('delete firewall group') for line in now)
    # The next run has only the groups left, and commits them.
    config = after(now)
    rest = run(objects, UNMS, True, config=config)[0]
    assert rest == later and groups_last(rest) == (rest, [])
    assert group.startswith(rest[0])


def test_a_member_or_new_group_does_not_wait():
    lines = ['delete firewall group address-group OFFICE address 192.0.2.10', 'set firewall group port-group WEB port 443',
             'delete firewall name OLD']
    assert groups_last(lines) == (lines, [])
