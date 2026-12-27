# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible.module_utils.connection import ConnectionError


class Failed(Exception):
    pass


class FakeModule(object):
    def __init__(self, diff=False):
        self._diff = diff
        self.failed = None

    def fail_json(self, **kwargs):
        self.failed = kwargs
        raise Failed(kwargs.get('msg'))


class FakeConnection(object):
    """Records calls; scripted answers for compare, confirm_pending and failures."""

    def __init__(self, compare='[edit]\n+foo', pending=(False, True), fail=None, configs=('set a',), rules=('1',), saved='[edit]'):
        self.calls = []
        self.compare = compare
        self.pending = list(pending)
        self.fail = fail or {}
        self.configs, self.rules, self.saved = list(configs), list(rules), saved

    def _maybe_fail(self, name):
        if name in self.fail:
            raise ConnectionError(self.fail[name])

    def edit_config(self, commands):
        self.calls.append(('edit_config', list(commands)))
        self._maybe_fail('edit_config')

    def get(self, command, *args, **kwargs):
        if 'iptables-save' in command:
            return self._next(self.rules)
        self.calls.append(('get', command))
        self._maybe_fail('get ' + command)
        return {'compare': self.compare, 'compare saved': self.saved}.get(command, '')

    @staticmethod
    def _next(answers):
        return answers.pop(0) if len(answers) > 1 else answers[0]

    def get_config(self):
        if len(self.configs) == 1 and self.configs[0] is None:
            raise ConnectionError('connection lost')
        return self._next(self.configs)

    def commit(self, comment=None, confirm_timeout=None):
        self.calls.append(('commit', comment, confirm_timeout))
        self._maybe_fail('commit')

    def confirm(self):
        self.calls.append(('confirm',))
        self._maybe_fail('confirm')

    def confirm_pending(self):
        self.calls.append(('confirm_pending',))
        return self.pending.pop(0) if len(self.pending) > 1 else self.pending[0]

    def discard_changes(self):
        self.calls.append(('discard_changes',))

    def names(self):
        return [c[0] if c[0] != 'get' else 'get ' + c[1] for c in self.calls]
