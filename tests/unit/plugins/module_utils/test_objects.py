# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import copy
import shlex

import pytest

from ansible.module_utils.common.arg_spec import ArgumentSpecValidator
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import purge, tree
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.fields import Context, interface_path
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.obj import (
    gather_all, secrets_near)
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.objects import OBJECTS

CONFIG = """
set firewall group address-group OFFICE address 192.0.2.10
set firewall group address-group OFFICE address 192.0.2.11
set firewall group address-group OFFICE description 'The office'
set firewall name WAN_IN default-action drop
set firewall name WAN_IN rule 10 action accept
set firewall name WAN_IN rule 10 state established enable
set firewall name WAN_IN rule 10 state new disable
set firewall name WAN_IN rule 20 action accept
set firewall name WAN_IN rule 20 destination group address-group OFFICE
set firewall name WAN_IN rule 20 destination port 443
set firewall name WAN_IN rule 20 disable
set firewall name OLD default-action accept
set interfaces ethernet eth0 address 192.0.2.1/24
set interfaces ethernet eth0 firewall in name WAN_IN
set interfaces ethernet eth0 firewall in modify balance
set interfaces bonding bond0 vif 4 firewall local name OLD
set service snmp community hush authorization ro
set service unms connection wss://uisp+hush2
set vpn l2tp remote-access authentication local-users username alice password hush3
set vpn l2tp remote-access authentication local-users username alice static-ip 198.51.100.9
"""


def running():
    return tree.parse_commands(CONFIG)


def values(name, options):
    result = ArgumentSpecValidator(OBJECTS[name].argument_spec()).validate(copy.deepcopy(options))
    assert not result.error_messages, (name, result.error_messages)
    return result.validated_parameters


def present(name, options, config=None, ctx=None, **more):
    ctx = ctx or Context(more.get('allow_empty', False))
    return OBJECTS[name].present(running() if config is None else config, values(name, options), ctx)


def absent(name, options):
    return OBJECTS[name].absent(running(), values(name, dict(options, state='absent')))


@pytest.mark.parametrize('name', sorted(OBJECTS))
def test_example_builds_once_and_reads_back(name):
    config = {}
    commands = present(name, OBJECTS[name].example, config)
    assert commands and all(line.startswith('set ') for line in commands)
    for line in commands:
        tree.add_path(config, shlex.split(line)[1:])
    assert present(name, OBJECTS[name].example, config) == []
    found, rest, ctx = gather_all(OBJECTS, config)
    if not ctx.secret_paths:
        assert rest == {}
        assert present(name, found[name][0], config) == []


def test_left_out_option_is_left_alone():
    assert present('firewall_group_address', dict(name='OFFICE', description='The office')) == []
    assert present('firewall_ruleset', dict(name='WAN_IN', default_action='drop')) == []


def test_a_list_is_complete():
    assert present('firewall_group_address', dict(name='OFFICE', address=['192.0.2.10', '192.0.2.12'])) == [
        'delete firewall group address-group OFFICE address 192.0.2.11',
        'set firewall group address-group OFFICE address 192.0.2.12']


def test_empty_list_needs_allow_empty():
    with pytest.raises(ValueError, match='allow_empty'):
        present('firewall_group_address', dict(name='OFFICE', address=[]))
    assert present('firewall_group_address', dict(name='OFFICE', address=[]), allow_empty=True) == [
        'delete firewall group address-group OFFICE address']


def test_rules_are_exact():
    commands = present('firewall_ruleset', dict(name='WAN_IN', rules=[
        dict(number=20, action='accept', destination=dict(port='443'))]))
    assert sorted(commands) == ['delete firewall name WAN_IN rule 10',
                                'delete firewall name WAN_IN rule 20 destination group',
                                'delete firewall name WAN_IN rule 20 disable']


def test_state_disable_is_the_same_as_left_out():
    rules = [dict(number=10, action='accept', state=['established']),
             dict(number=20, action='accept', enabled=False, destination=dict(address_group='OFFICE', port='443'))]
    assert present('firewall_ruleset', dict(name='WAN_IN', rules=rules)) == []


def test_a_number_declared_twice_is_refused():
    with pytest.raises(ValueError, match='twice'):
        present('firewall_ruleset', dict(name='WAN_IN', rules=[dict(number=1, action='drop'), dict(number=1, action='drop')]))


def test_binding_moves_without_touching_the_other_one():
    commands = present('firewall_ruleset', dict(name='WAN_IN', interfaces=[
        dict(interface='bond0.4', direction='local')]))
    assert commands == ['delete interfaces ethernet eth0 firewall in name WAN_IN',
                        'set interfaces bonding bond0 vif 4 firewall local name WAN_IN']


def test_absent_rule_set_is_unbound():
    assert sorted(absent('firewall_ruleset', dict(name='WAN_IN'))) == [
        'delete firewall name WAN_IN', 'delete interfaces ethernet eth0 firewall in name WAN_IN']
    assert absent('firewall_ruleset', dict(name='NONE')) == []


def test_secret_left_out_is_kept():
    users = [dict(username='alice', static_ip='198.51.100.9')]
    assert present('vpn_l2tp_remote_access', dict(authentication=dict(local_users=users))) == []


def test_gather_hides_secrets():
    found, rest, ctx = gather_all(OBJECTS, running())
    assert ctx.secrets == set(['hush', 'wss://uisp+hush2', 'hush3'])
    assert 'hush' not in repr(found) + repr(ctx.secret_paths)


def test_interface_names():
    assert interface_path('bond0.4') == ('interfaces', 'bonding', 'bond0', 'vif', '4')
    for bad in ('nope0', 'eth', 'eth0.x', 'eth0 x'):
        with pytest.raises(ValueError):
            interface_path(bad)


def declared(name, options):
    ctx = Context()
    present(name, options, ctx=ctx)
    return dict(declared=[tree.command('set', path) for path in ctx.declared])


def test_purge_finds_what_is_not_declared():
    result = declared('firewall_ruleset', dict(name='WAN_IN', default_action='drop'))
    tree_of = tree.parse_commands('\n'.join(purge.collect([dict(results=[result])])))
    paths = purge.in_scope(running(), tree_of, [('firewall', 'name')])
    assert paths == [('firewall', 'name', 'WAN_IN', 'rule'), ('firewall', 'name', 'OLD')]
    assert purge.bindings(running(), OBJECTS, paths) == [
        ('interfaces', 'bonding', 'bond0', 'vif', '4', 'firewall', 'local', 'name', 'OLD')]


def test_purge_treats_a_masked_word_as_declared():
    lines = tree.parse_commands("set service snmp community ********\nset service unms connection wss://********")
    config = tree.parse_commands("set service snmp community hush\nset service unms connection wss://hush2")
    assert purge.in_scope(config, lines, [('service',)]) == []


def test_purge_refuses_an_unknown_declaration():
    for bad in ([dict(failed=True, declared=[])], [dict(skipped=True)], [dict(changed=False)], ['x'],
                [dict(results=[dict(skipped=True)])]):
        with pytest.raises(ValueError):
            purge.collect(bad)
    with pytest.raises(ValueError, match='everything'):
        purge.in_scope(running(), {}, [('firewall', 'name')])


def test_a_masked_value_is_refused():
    with pytest.raises(ValueError, match='masked'):
        present('firewall_group_address', dict(name='OFFICE', description='the ******** range'))


def test_a_secret_is_only_masked_near_where_it_is():
    config = running()
    assert secrets_near(OBJECTS, config, [('firewall', 'name')]) == set()
    assert secrets_near(OBJECTS, config, [('service', 'snmp')]) == set(['hush'])
    assert secrets_near(OBJECTS, config, [('service',)]) == set(['hush', 'wss://uisp+hush2'])


def test_secrets_without_an_option_are_found():
    config = tree.parse_commands('set vpn ipsec site-to-site peer 192.0.2.7 authentication pre-shared-secret hush4')
    dummy, rest, ctx = gather_all(OBJECTS, config)
    assert rest and ctx.secrets == set(['hush4'])


V3 = """
set service snmp v3 engineid 0x01
set service snmp v3 group OLD view OLD
set service snmp v3 user bob auth encrypted-key 0xhush
set service snmp v3 user bob auth type sha
set service snmp v3 user bob engineid 0x01
set service snmp v3 user bob group OLD
set service snmp v3 view OLD oid 1
"""


def test_a_name_is_set_before_what_uses_it():
    commands = present('snmp', dict(v3=dict(
        users=[dict(name='bob', auth=dict(type='sha'), group='NEW')], groups=[dict(name='NEW', view='NEW')],
        views=[dict(name='NEW', oids=[dict(oid='1')])])), tree.parse_commands(V3))
    order = [commands.index('set service snmp v3 ' + line)
             for line in ('view NEW oid 1', 'group NEW view NEW', 'user bob group NEW')]
    assert order == sorted(order)


def test_what_the_device_fills_in_is_kept_and_not_purged():
    config, ctx = tree.parse_commands(V3), Context()
    options = dict(v3=dict(users=[dict(name='bob', auth=dict(type='sha'), group='OLD')]))
    assert present('snmp', options, config, ctx) == []
    lines = tree.parse_commands('\n'.join(tree.command('set', path) for path in ctx.declared + ctx.kept))
    assert purge.in_scope(config, lines, [('service', 'snmp', 'v3', 'user')]) == []


def test_a_new_key_replaces_the_encrypted_one():
    options = dict(v3=dict(users=[dict(name='bob', group='OLD', auth=dict(type='sha', plaintext_key='hush-hush'))]))
    assert present('snmp', options, tree.parse_commands(V3)) == [
        'delete service snmp v3 user bob auth encrypted-key',
        'set service snmp v3 user bob auth plaintext-key hush-hush']


def test_pppoe_on_an_interface_and_a_vlan():
    config = tree.parse_commands('set interfaces ethernet eth0 pppoe 0 user-id a\n'
                                 'set interfaces ethernet eth1 vif 7 pppoe 1 user-id b\n'
                                 'set interfaces ethernet eth1 vif 7 pppoe 1 firewall in name WAN_IN\n'
                                 'set firewall name WAN_IN default-action drop')
    found, rest, dummy = gather_all(OBJECTS, config)
    assert [(item['interface'], item['unit']) for item in found['interface_pppoe']] == [('eth0', 0), ('eth1.7', 1)]
    assert found['firewall_ruleset'][0]['interfaces'] == [dict(interface='pppoe1', direction='in')]
    assert present('firewall_ruleset', dict(name='WAN_IN', interfaces=[dict(interface='pppoe0', direction='in')]),
                   config) == ['delete interfaces ethernet eth1 vif 7 pppoe 1 firewall in name WAN_IN',
                               'set interfaces ethernet eth0 pppoe 0 firewall in name WAN_IN']
    with pytest.raises(ValueError, match='interface_pppoe first'):
        present('firewall_ruleset', dict(name='WAN_IN', interfaces=[dict(interface='pppoe9', direction='in')]), config)


def test_bgp_neighbors_are_exact():
    config = tree.parse_commands("""
set policy prefix-list IN rule 10 action permit
set protocols bgp 64512 neighbor 192.0.2.31 remote-as 64513
set protocols bgp 64512 neighbor 192.0.2.31 password hush
set protocols bgp 64512 neighbor 192.0.2.31 soft-reconfiguration inbound
set protocols bgp 64512 neighbor 192.0.2.32 remote-as 64513
""")
    ctx = Context()
    commands = present('bgp', dict(asn=64512, neighbors=[
        dict(address='192.0.2.31', remote_as=64513, prefix_list={'import': 'IN'})]), config, ctx)
    assert sorted(commands) == [
        'delete protocols bgp 64512 neighbor 192.0.2.31 soft-reconfiguration',
        'delete protocols bgp 64512 neighbor 192.0.2.32',
        'set protocols bgp 64512 neighbor 192.0.2.31 prefix-list import IN']
    assert ctx.kept  # the password stays, and edgeos_purge knows
