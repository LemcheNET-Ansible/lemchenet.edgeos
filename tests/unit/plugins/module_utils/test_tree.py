# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest

from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import tree

RUNNING = """set firewall group address-group HOST_A address '192.0.2.1'
set firewall group address-group HOST_A address '192.0.2.2'
set firewall group address-group HOST_A description 'old text'
set firewall name WAN_IN default-action 'drop'
set firewall name WAN_IN rule 10 action 'accept'
set firewall name WAN_IN rule 20 action 'drop'
set firewall name WAN_IN rule 20 log 'enable'
set service upnp2 listen-on 'switch0'"""

GROUP = ('firewall', 'group', 'address-group', 'HOST_A')
WAN_IN = ('firewall', 'name', 'WAN_IN')


def diff(config, replace=(), absent=()):
    return tree.diff(tree.parse_commands(RUNNING), tree.from_data(config), list(replace), list(absent))


def declared(replace):
    """What the device has at these paths, as data: the declaration that changes nothing."""
    running = tree.parse_commands(RUNNING)
    found = {}
    for path in replace:
        tree.add_path(found, path)
        tree.get_path(found, path).update(tree.get_path(running, path))
    return tree.to_data(found)


def test_declaring_what_is_there_changes_nothing():
    paths = [GROUP, WAN_IN]
    assert diff(declared(paths), paths) == []


def test_undeclared_is_deleted_at_the_highest_node_and_before_sets():
    config = {'firewall': {'name': {'WAN_IN': {'default-action': 'reject', 'rule': {10: {'action': 'accept'}}}}}}
    assert diff(config, [WAN_IN]) == [
        'delete firewall name WAN_IN default-action drop',
        'delete firewall name WAN_IN rule 20',
        'set firewall name WAN_IN default-action reject',
    ]


def test_list_values_and_quoting():
    config = {'firewall': {'group': {'address-group': {'HOST_A': {
        'address': ['192.0.2.2', '192.0.2.3'], 'description': 'new text'}}}}}
    assert diff(config, [GROUP]) == [
        'delete firewall group address-group HOST_A address 192.0.2.1',
        "delete firewall group address-group HOST_A description 'old text'",
        'set firewall group address-group HOST_A address 192.0.2.3',
        "set firewall group address-group HOST_A description 'new text'",
    ]


def test_new_path_and_valueless_node():
    config = {'service': {'lldp': None}}
    assert diff(config, [('service', 'lldp')]) == ['set service lldp']


def test_absent_deletes_only_what_exists():
    assert diff({}, absent=[('service', 'upnp2'), ('service', 'nat')]) == ['delete service upnp2']


def test_nested_replace_paths_are_handled_once():
    paths = [WAN_IN + ('rule',), WAN_IN]
    config = declared([WAN_IN])
    config['firewall']['name']['WAN_IN']['default-action'] = 'accept'
    assert diff(config, paths) == [
        'delete firewall name WAN_IN default-action drop',
        'set firewall name WAN_IN default-action accept',
    ]


@pytest.mark.parametrize('config, replace, absent, message', [
    ({}, [WAN_IN], [], 'not declared'),
    ({'service': {'lldp': {}}}, [], [], 'not covered'),
    ({'service': {'lldp': {}}}, [('service', 'lldp')], [('service', 'lldp')], 'in absent but declared'),
])
def test_ambiguous_declarations_are_refused(config, replace, absent, message):
    with pytest.raises(ValueError, match=message):
        diff(config, replace, absent)


@pytest.mark.parametrize('value', ["it's", 'why?', 'two\nlines'])
def test_unsafe_values_are_refused(value):
    with pytest.raises(ValueError, match='cannot send'):
        diff({'system': {'host-name': value}}, [('system', 'host-name')])


@pytest.mark.parametrize('config', [{'a': True}, {'a': [{'b': 'c'}]}])
def test_bad_types_are_refused(config):
    with pytest.raises(ValueError):
        tree.from_data(config)


def test_multi_line_values_parse():
    assert tree.parse_commands("set a b 'one\ntwo'") == {'a': {'b': {'one\ntwo': {}}}}


def test_present_and_absent_change_single_members_once():
    member = GROUP + ('address',)
    assert tree.diff(tree.parse_commands(RUNNING), {}, [], [member + ('192.0.2.1',), member + ('192.0.2.9',)],
                     [member + ('192.0.2.2',), member + ('192.0.2.3',), member + ('192.0.2.3',)]) == [
        'delete firewall group address-group HOST_A address 192.0.2.1',
        'set firewall group address-group HOST_A address 192.0.2.3',
    ]


def test_absent_under_a_replace_path_is_deleted_once():
    config = declared([WAN_IN])
    del config['firewall']['name']['WAN_IN']['rule']['20']
    assert diff(config, [WAN_IN], [WAN_IN + ('rule', '20')]) == ['delete firewall name WAN_IN rule 20']


def test_present_and_absent_together_are_refused():
    with pytest.raises(ValueError, match='both'):
        tree.diff({}, {}, [], [GROUP], [GROUP + ('address', '192.0.2.1')])
