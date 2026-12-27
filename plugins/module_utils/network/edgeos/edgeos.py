# This code is part of Ansible, but is an independent component.
# This particular file snippet, and this file snippet only, is BSD licensed.
# Modules you write using this snippet, which is embedded dynamically by Ansible
# still belong to the author of the module, and may assign their own license
# to the complete work.
#
# (c) 2018 Red Hat Inc.
#
# Redistribution and use in source and binary forms, with or without modification,
# are permitted provided that the following conditions are met:
#
#    * Redistributions of source code must retain the above copyright
#      notice, this list of conditions and the following disclaimer.
#    * Redistributions in binary form must reproduce the above copyright notice,
#      this list of conditions and the following disclaimer in the documentation
#      and/or other materials provided with the distribution.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
# ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
# WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED.
# IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT,
# INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO,
# PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
# LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE
# USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
#

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json
from ansible.module_utils.common.text.converters import to_text
from ansible_collections.ansible.netcommon.plugins.module_utils.network.common.utils import to_list
from ansible.module_utils.connection import Connection, ConnectionError

_DEVICE_CONFIGS = None
# Without counters, comments and times.
ACTIVE_RULES = "(sudo -n iptables-save; sudo -n ip6tables-save) 2>/dev/null | grep -v '^[#:]' | md5sum"


def get_connection(module):
    if hasattr(module, '_edgeos_connection'):
        return module._edgeos_connection

    capabilities = get_capabilities(module)
    network_api = capabilities.get('network_api')
    if network_api == 'cliconf':
        module._edgeos_connection = Connection(module._socket_path)
    else:
        module.fail_json(msg='Invalid connection type %s' % network_api)

    return module._edgeos_connection


def get_capabilities(module):
    if hasattr(module, '_edgeos_capabilities'):
        return module._edgeos_capabilities

    capabilities = Connection(module._socket_path).get_capabilities()
    module._edgeos_capabilities = json.loads(capabilities)
    return module._edgeos_capabilities


def get_config(module):
    global _DEVICE_CONFIGS

    if _DEVICE_CONFIGS is not None:
        return _DEVICE_CONFIGS
    else:
        connection = get_connection(module)
        out = connection.get_config()
        cfg = to_text(out, errors='surrogate_then_replace').strip()
        _DEVICE_CONFIGS = cfg
        return cfg


def run_commands(module, commands, check_rc=True):
    responses = list()
    connection = get_connection(module)

    for cmd in to_list(commands):
        if isinstance(cmd, dict):
            command = cmd['command']
            prompt = cmd['prompt']
            answer = cmd['answer']
        else:
            command = cmd
            prompt = None
            answer = None

        try:
            out = connection.get(command, prompt, answer)
        except ConnectionError as exc:
            module.fail_json(msg=to_text(exc))

        try:
            out = to_text(out, errors='surrogate_or_strict')
        except UnicodeError:
            module.fail_json(msg=u'Failed to decode output from %s: %s' %
                             (cmd, to_text(out)))

        responses.append(out)

    return responses


def confirm_pending(module):
    """True while a commit-confirm on the device waits for confirm."""
    try:
        return get_connection(module).confirm_pending()
    except ConnectionError as exc:
        module.fail_json(msg=to_text(exc))


def _discard(connection):
    """Leave configure mode and drop the session's changes; never raises."""
    try:
        connection.discard_changes()
    except ConnectionError:
        pass


def _shown(out):
    """The output of a compare, without the configure-mode prompt's "[edit]" line that can trail it."""
    out = to_text(out, errors='surrogate_or_strict').strip()
    while out.endswith('[edit]'):
        out = out[:-len('[edit]')].rstrip()
    return '' if out.startswith('No changes') else out


def unsaved(module):
    """Where the running configuration differs from the saved one, as compare's "[edit ...]" lines. Not what differs:
    that can be a secret that this module does not know."""
    connection = get_connection(module)
    try:
        connection.get('configure')
        out = _shown(connection.get('compare saved'))
    except ConnectionError as exc:
        module.fail_json(msg='cannot compare the running configuration with the saved one: %s' % to_text(exc))
    finally:
        _discard(connection)
    if not out:
        return []
    return [line for line in out.splitlines() if line.startswith('[edit')] or ['[edit]']


def _state(connection):
    """The running configuration and a fingerprint of the active firewall. Both, because EdgeOS can change the active rules
    of a rule set and then record that the rule set failed, so that its configuration looks untouched."""
    config = to_text(connection.get_config(), errors='surrogate_then_replace').strip()
    return config, to_text(connection.get(ACTIVE_RULES), errors='surrogate_then_replace').strip()


def _failed_commit(connection, before, confirm_timeout):
    """After a failed commit: EdgeOS applies what it can and does not undo it. Cancels the rollback reboot only if the
    device is as it was. Returns what to tell, and whether the device is (or can be) half applied."""
    _discard(connection)
    back = 'It reboots into its saved configuration within %s minutes; do not confirm or save.' % confirm_timeout
    try:
        pending = bool(confirm_timeout) and connection.confirm_pending()
        same = _state(connection) == before
    except ConnectionError as exc:
        return 'The device may be half applied: reading it back failed (%s). Do not confirm or save; %s' % (
            to_text(exc), 'the rollback reboot was not cancelled.' if confirm_timeout else 'check it by hand.'), True
    if not same:
        return 'THE DEVICE IS HALF APPLIED: part of the change is active. ' + (
            back if pending else 'No reboot is scheduled. Do not save: a reboot brings the saved configuration back.'), True
    if not pending:
        return 'The device is as it was before.', False
    try:
        connection.get('configure')
        connection.confirm()
        connection.get('exit')
    except ConnectionError as exc:
        return 'The device is as it was before, but the rollback reboot could not be cancelled (%s): run confirm on ' \
               'the device.' % to_text(exc), False
    return 'The device is as it was before, and the rollback reboot was cancelled.', False


def load_config(module, commands, commit=False, comment=None, confirm_timeout=None, save_before=False):
    """Load commands into a configure session; commit, or discard.

    Returns the device's compare output (the diff), or None if the session holds no change.
    Any failure discards the session first, so the device is never left in configure mode with a
    partial candidate. With confirm_timeout, the commit is a commit-confirm; if that commit fails,
    the scheduled rollback reboot is cancelled only if the device is as it was before.
    """
    connection = get_connection(module)
    before = None
    if commit:
        try:
            before = _state(connection)
        except ConnectionError as exc:
            module.fail_json(msg='reading the device before the commit failed: %s' % to_text(exc))

    try:
        connection.edit_config(commands)
    except ConnectionError as exc:
        _discard(connection)
        module.fail_json(msg='loading the configuration failed, session discarded: %s' % to_text(exc))

    try:
        # Deleting and re-setting a subtree to the same values marks the session changed, and compare
        # can then print nothing: no diff means no change, never a commit.
        diff = _shown(connection.get('compare')) or None
    except ConnectionError as exc:
        _discard(connection)
        module.fail_json(msg='compare failed, session discarded: %s' % to_text(exc))

    if not commit or diff is None:
        _discard(connection)
        return diff

    if save_before:
        try:
            connection.get('save')
        except ConnectionError as exc:
            _discard(connection)
            module.fail_json(msg='save before commit failed, session discarded: %s' % to_text(exc))

    try:
        connection.commit(comment, confirm_timeout)
    except ConnectionError as exc:
        state, half = _failed_commit(connection, before, confirm_timeout)
        module.fail_json(msg='%s The commit failed: %s' % (state, to_text(exc)), half_applied=half)

    if confirm_timeout and not connection.confirm_pending():
        connection.get('exit')
        module.fail_json(msg='commit-confirm committed but no rollback reboot is scheduled; check the device')

    connection.get('exit')
    return diff
