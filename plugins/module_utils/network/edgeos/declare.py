# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""What every declarative module shares: the commit options, and loading computed commands."""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible.module_utils.common.text.converters import to_native
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import tree
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.edgeos import (
    confirm_pending, get_config, load_config, run_commands, unsaved)

MUTUALLY_EXCLUSIVE = [('save', 'confirm_timeout')]
PENDING = 'a commit-confirm is pending on the device: confirm it or let it roll back first'


def commit_spec():
    return dict(
        commit=dict(type='bool', default=True),
        comment=dict(default='configured by lemchenet.edgeos'),
        confirm_timeout=dict(type='int'),
        save_before=dict(type='bool'),
        require_saved=dict(type='bool', default=False),
        save=dict(type='bool', default=False),
    )


def running_tree(module):
    confirm_timeout = module.params['confirm_timeout']
    if confirm_timeout is not None and not 1 <= confirm_timeout <= 60:
        module.fail_json(msg='confirm_timeout must be 1 to 60 minutes')
    try:
        return tree.parse_commands(get_config(module))
    except ValueError as exc:
        module.fail_json(msg=to_native(exc))


def apply(module, commands, result):
    """Load commands and commit them as the commit options say; fills result."""
    result['commands'] = commands
    if not module.params['commit']:
        return
    if not commands:
        # An earlier run may have committed without saving.
        if module.params['save'] and not module.check_mode:
            if confirm_pending(module):
                module.fail_json(msg=PENDING)
            run_commands(module, commands=['configure', 'save', 'exit'])
        return

    commit = not module.check_mode
    confirm_timeout = module.params['confirm_timeout']
    save_before = module.params['save_before']
    if save_before is None:
        save_before = bool(confirm_timeout)
    if commit and confirm_pending(module):
        # Committing now would roll back with the pending change, and saving would make it permanent.
        module.fail_json(msg=PENDING)
    if module.params['require_saved']:
        result['unsaved'] = unsaved(module)
        if commit and result['unsaved']:
            module.fail_json(msg='the running configuration is not the saved one, so nothing was committed. It differs in: %s. '
                                 'Save it if it is right; reboot the device if a commit failed halfway.' % ', '.join(result['unsaved']),
                             unsaved=result['unsaved'])

    compare = load_config(module, commands, commit=commit, comment=module.params['comment'],
                          confirm_timeout=confirm_timeout, save_before=save_before)
    if compare is None:
        return
    result['changed'] = True
    result['compare'] = compare
    if module._diff:
        result['diff'] = {'prepared': compare}
    if commit and confirm_timeout:
        result['confirm_pending'] = True
        result['confirm_timeout'] = confirm_timeout
    if commit and module.params['save']:
        run_commands(module, commands=['configure', 'save', 'exit'])
