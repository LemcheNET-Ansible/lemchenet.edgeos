# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import re

import pytest

from ansible.errors import AnsibleConnectionFailure
from ansible_collections.lemchenet.edgeos.plugins.cliconf import edgeos


class Cliconf(edgeos.Cliconf):
    def __init__(self, reply=''):  # no connection
        self.sent = []
        self.reply = reply

    def send_command(self, command=None, **kwargs):
        self.sent.append((command, kwargs))
        return self.reply


def test_commit_confirm_answers_the_prompt():
    c = Cliconf()
    c.commit(comment='say "hi"', confirm_timeout=10)
    command, kwargs = c.sent[0]
    assert command == "commit-confirm 10 comment \"say 'hi'\""
    assert kwargs == {'prompt': edgeos.COMMIT_CONFIRM_PROMPT, 'answer': 'y'}
    assert re.search(kwargs['prompt'], 'commit-confirm will automatically reboot in 10 minutes unless confirmed\nProceed? [yes]')


def test_plain_commit():
    c = Cliconf()
    c.commit()
    assert c.sent == [('commit', {})]


@pytest.mark.parametrize('reply,pending', [
    ("test -e /var/run/confirm.job && echo EDGEOS-CONFIRM-'PENDING' || echo EDGEOS-CONFIRM-'NONE'\nEDGEOS-CONFIRM-NONE", False),
    ("EDGEOS-CONFIRM-PENDING", True),
])
def test_confirm_pending_ignores_the_echoed_command(reply, pending):
    assert Cliconf(reply).confirm_pending() is pending


def test_confirm_pending_unreadable_reply_raises():
    with pytest.raises(AnsibleConnectionFailure):
        Cliconf('garbage').confirm_pending()
