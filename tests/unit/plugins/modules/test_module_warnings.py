# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""The warnings in the output of the real modules, and that ansible-core does not call anything in it deprecated."""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json

import pytest

from ansible.module_utils.testing import patch_module_args
from ansible_collections.lemchenet.edgeos.plugins.modules import edgeos_command, edgeos_config, edgeos_facts


def output(module, capsys, **args):
    with patch_module_args(args):
        with pytest.raises(SystemExit):
            module.main()
    result = json.loads(capsys.readouterr().out)
    assert not result.get('failed'), result
    assert not result.get('deprecations'), result
    return result, str(result.get('warnings', ''))


def test_command_warns_about_what_check_mode_skips(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(edgeos_command, 'run_commands', lambda module, commands: ran.extend(commands) or ['EdgeOS'])
    result, warnings = output(edgeos_command, capsys, commands=['show version', 'reboot'], _ansible_check_mode=True)
    assert [item['command'] for item in ran] == ['show version']
    assert result['stdout'] == ['EdgeOS']
    assert 'not executing reboot' in warnings


@pytest.mark.parametrize('pending', [True, False])
def test_config_warns_only_about_a_pending_confirm(monkeypatch, capsys, pending):
    monkeypatch.setattr(edgeos_config, 'confirm_pending', lambda module: pending)
    monkeypatch.setattr(edgeos_config, 'get_config', lambda module: '')
    monkeypatch.setattr(edgeos_config, 'load_config', lambda module, commands, **kwargs: '+host-name router1')
    result, warnings = output(edgeos_config, capsys, lines=['set system host-name router1'])
    assert result['changed']
    assert ('a commit-confirm is pending' in warnings) == pending


def test_facts_returns_only_facts(monkeypatch, capsys):
    class Default(object):
        facts = {'hostname': 'router1'}

        def __init__(self, module):
            pass

        def populate(self):
            pass

    monkeypatch.setattr(edgeos_facts, 'FACT_SUBSETS', {'default': Default})
    monkeypatch.setattr(edgeos_facts, 'VALID_SUBSETS', frozenset(['default']))
    result, warnings = output(edgeos_facts, capsys, gather_subset=['default'])
    assert result['ansible_facts']['ansible_net_hostname'] == 'router1'
    assert not warnings
