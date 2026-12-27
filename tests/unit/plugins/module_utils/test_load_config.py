# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest

from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import edgeos
from ansible_collections.lemchenet.edgeos.tests.unit.plugins.fakes import Failed, FakeConnection, FakeModule

CMDS = ['set firewall name LAN_IN rule 68 action accept']


def run(conn, **kwargs):
    module = FakeModule()
    module._edgeos_connection = conn
    return module, edgeos.load_config(module, CMDS, **kwargs)


def test_check_mode_discards():
    conn = FakeConnection()
    dummy, diff = run(conn, commit=False)
    assert diff == '[edit]\n+foo'
    assert conn.names() == ['edit_config', 'get compare', 'discard_changes']


def test_no_change_discards_and_does_not_commit():
    conn = FakeConnection(compare='No changes between working and active configurations')
    dummy, diff = run(conn, commit=True, confirm_timeout=10, save_before=True)
    assert diff is None
    assert 'commit' not in conn.names()
    assert conn.names()[-1] == 'discard_changes'


def test_empty_compare_does_not_commit():
    for out in ('', '\n', '[edit]', '\n[edit]\n'):
        conn = FakeConnection(compare=out)
        dummy, diff = run(conn, commit=True, confirm_timeout=10, save_before=True)
        assert diff is None
        assert 'commit' not in conn.names()
        assert conn.names()[-1] == 'discard_changes'


def test_commit_confirm_saves_first_and_checks_the_rollback():
    conn = FakeConnection(pending=[True])
    dummy, diff = run(conn, commit=True, comment='c', confirm_timeout=10, save_before=True)
    assert diff == '[edit]\n+foo'
    assert conn.names() == ['edit_config', 'get compare', 'get save', 'commit', 'confirm_pending', 'get exit']
    assert ('commit', 'c', 10) in conn.calls


def test_plain_commit():
    conn = FakeConnection()
    run(conn, commit=True)
    assert conn.names() == ['edit_config', 'get compare', 'commit', 'get exit']


def test_failed_set_discards_the_session():
    conn = FakeConnection(fail={'edit_config': 'Set failed'})
    with pytest.raises(Failed, match='session discarded'):
        run(conn, commit=True, confirm_timeout=10)
    assert conn.names() == ['edit_config', 'discard_changes']


def failed(**kwargs):
    conn = FakeConnection(fail={'commit': 'Commit failed'}, **kwargs)
    module = FakeModule()
    module._edgeos_connection = conn
    return conn, module


def test_failed_commit_that_changed_nothing_cancels_the_rollback_reboot():
    conn, module = failed(pending=[True])
    with pytest.raises(Failed, match='as it was before, and the rollback reboot was cancelled'):
        edgeos.load_config(module, CMDS, commit=True, confirm_timeout=10, save_before=True)
    assert conn.names()[-5:] == ['discard_changes', 'confirm_pending', 'get configure', 'confirm', 'get exit']
    assert module.failed['half_applied'] is False


@pytest.mark.parametrize('after', [
    dict(configs=['set a', 'set b']),   # the configuration changed
    dict(rules=['1', '2']),             # only the active firewall did
    dict(configs=['set a', None]),      # the device cannot be read any more
])
def test_half_applied_commit_keeps_the_rollback_reboot(after):
    conn, module = failed(pending=[True], **after)
    with pytest.raises(Failed, match='(?i)half applied.*do not confirm or save'):
        edgeos.load_config(module, CMDS, commit=True, confirm_timeout=10, save_before=True)
    assert 'confirm' not in conn.names()
    assert module.failed['half_applied'] is True


def test_half_applied_plain_commit_says_that_no_reboot_comes():
    conn, module = failed(configs=['set a', 'set b'])
    with pytest.raises(Failed, match='No reboot is scheduled. Do not save'):
        edgeos.load_config(module, CMDS, commit=True)
    assert 'get save' not in conn.names()


def test_unsaved_names_only_the_place():
    for saved, where in (('[edit]', []), ('', []), ('[edit system login]\n>password hush\n[edit]', ['[edit system login]']),
                         ('+foo hush', ['[edit]'])):
        conn = FakeConnection(saved=saved)
        module = FakeModule()
        module._edgeos_connection = conn
        assert edgeos.unsaved(module) == where
        assert conn.names() == ['get configure', 'get compare saved', 'discard_changes']


def test_failed_save_before_does_not_commit():
    conn = FakeConnection(fail={'get save': 'save failed'})
    with pytest.raises(Failed, match='save before commit failed'):
        run(conn, commit=True, confirm_timeout=10, save_before=True)
    assert 'commit' not in conn.names()
    assert conn.names()[-1] == 'discard_changes'


def test_commit_without_scheduled_rollback_fails():
    conn = FakeConnection(pending=[False])
    with pytest.raises(Failed, match='no rollback reboot is scheduled'):
        run(conn, commit=True, confirm_timeout=10)


def test_trailing_edit_prompt_is_dropped():
    conn = FakeConnection(compare='[edit firewall]\n+rule 68 {\n+}\n[edit]')
    dummy, diff = run(conn, commit=False)
    assert diff == '[edit firewall]\n+rule 68 {\n+}'
