# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest

from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import declare, tree
from ansible_collections.lemchenet.edgeos.plugins.modules import edgeos_declare
from ansible_collections.lemchenet.edgeos.tests.unit.plugins.fakes import Failed, FakeConnection, FakeModule

RUNNING = "set service upnp2 listen-on 'switch0'"


def run(check_mode=False, pending=(False, True), saved='[edit]', **params):
    module = FakeModule()
    module.check_mode = check_mode
    module.params = dict(commit=True, comment='c', confirm_timeout=None, save_before=None, save=False, require_saved=False)
    module.params.update(params)
    conn = module._edgeos_connection = FakeConnection(pending=pending, saved=saved)
    result = dict(changed=False)
    declare.apply(module, ['delete service upnp2'], result)
    return conn, result


def test_check_mode_discards():
    conn, result = run(check_mode=True)
    assert result['changed'] and result['commands'] == ['delete service upnp2']
    assert conn.names() == ['edit_config', 'get compare', 'discard_changes']


def test_commit_false_only_computes():
    conn, result = run(commit=False)
    assert result == {'changed': False, 'commands': ['delete service upnp2']}
    assert conn.names() == []


def test_commit_confirm_saves_first_and_reports_pending():
    conn, result = run(confirm_timeout=10)
    assert result['confirm_pending'] and result['confirm_timeout'] == 10
    assert conn.names()[1:5] == ['edit_config', 'get compare', 'get save', 'commit']


def test_pending_confirm_refuses_before_loading_or_saving():
    with pytest.raises(Failed, match='pending'):
        run(pending=(True,), save=True)


def test_require_saved_refuses_before_loading_or_saving():
    with pytest.raises(Failed, match='nothing was committed. It differs in: \\[edit firewall\\]'):
        run(require_saved=True, confirm_timeout=10, saved='[edit firewall]\n+foo')
    conn, result = run(require_saved=True, confirm_timeout=10)
    assert result['changed'] and result['unsaved'] == []


def test_require_saved_only_reports_in_check_mode():
    conn, result = run(check_mode=True, require_saved=True, saved='[edit firewall]\n+foo')
    assert result['changed'] and result['unsaved'] == ['[edit firewall]']
    assert 'commit' not in conn.names()


def test_gather_round_trips_to_no_change():
    running = tree.parse_commands(RUNNING)
    path = ('service', 'upnp2')
    gathered = edgeos_declare.gather(running, [path, ('service', 'absent')])
    assert gathered == {'service': {'upnp2': {'listen-on': 'switch0'}}}
    assert tree.diff(running, tree.from_data(gathered), [path], []) == []
