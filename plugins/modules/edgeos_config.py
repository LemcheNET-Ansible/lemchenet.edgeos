#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) 2018 Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type


DOCUMENTATION = '''
---
module: edgeos_config
author:
  - LemcheNET Ansible (@LemcheNET-Ansible)
  - "Nathaniel Case (@Qalthos)"
  - "Sam Doran (@samdoran)"
short_description: Manage EdgeOS configuration on remote device
version_added: 1.0.0
description:
  - This module provides configuration file management of EdgeOS
    devices. It provides arguments for managing both the
    configuration file and state of the active configuration. All
    configuration statements are based on `set` and `delete` commands
    in the device configuration.
  - "This is a network module and requires the C(connection: network_cli) in order
    to work properly."
  - For more information please see the L(Network Guide,https://docs.ansible.com/ansible/latest/network/getting_started/index.html).
notes:
  - Tested against EdgeOS 1.9.7 (upstream) and v3.0.1 (this fork).
  - Fork of C(community.network.edgeos_config) 5.1.0. Changes - C(confirm_timeout) and C(save_before)
    (commit-confirm, see M(lemchenet.edgeos.edgeos_confirm)); a failed load or commit discards the
    configure session instead of leaving it open; C(src) may hold C(#) comments and blank lines;
    C(match=none) loads every line (upstream ignored it); C(src) is not templated; C(changed) and the diff come from the
    device's C(compare), so lines the device already has don't report a change.
  - Setting C(ANSIBLE_PERSISTENT_COMMAND_TIMEOUT) to 30 is recommended since
    the save command can take longer than the default of 10 seconds on
    some EdgeOS hardware.
options:
  lines:
    description:
      - The ordered set of configuration lines to be managed and
        compared with the existing configuration on the remote
        device.
    type: list
    elements: str
  src:
    type: path
    description:
      - The C(src) argument specifies the path to the source config
        file to load. The source config file can either be in
        bracket format or set format. It is loaded as it is; unlike
        upstream, it is not templated (template it first with
        M(ansible.builtin.template) if it needs variables). Relative paths
        are looked up in C(files/), then C(templates/).
  match:
    type: str
    description:
      - The C(match) argument controls the method used to match
        against the current active configuration. By default, the
        desired config is matched against the active config and the
        deltas are loaded. If the C(match) argument is set to C(none)
        the active configuration is ignored and the configuration is
        always loaded.
    default: line
    choices: ['line', 'none']
  backup:
    description:
      - The C(backup) argument will backup the current device's active
        configuration to the Ansible control host prior to making any
        changes. If the C(backup_options) value is not given, the backup
        file will be located in the backup folder in the playbook root
        directory or role root directory if the playbook is part of an
        ansible role. If the directory does not exist, it is created.
    type: bool
    default: 'no'
  comment:
    type: str
    description:
      - Allows a commit description to be specified to be included
        when the configuration is committed. If the configuration is
        not changed or committed, this argument is ignored.
    default: 'configured by edgeos_config'
  config:
    type: str
    description:
      - The C(config) argument specifies the base configuration to use
        to compare against the desired configuration. If this value
        is not specified, the module will automatically retrieve the
        current active configuration from the remote device.
  save:
    description:
      - The C(save) argument controls whether or not changes made
        to the active configuration are saved to disk. This is
        independent of committing the config. When set to C(True), the
        active configuration is saved.
    type: bool
    default: 'no'
  confirm_timeout:
    description:
      - Commit with EdgeOS C(commit-confirm) instead of C(commit). The device schedules a reboot into
        its saved boot configuration in this many minutes (1 to 60) and then commits.
      - Run M(lemchenet.edgeos.edgeos_confirm) within that time to keep the change; otherwise the
        device reboots and the change is gone.
      - Refused while another commit-confirm is pending. If the commit fails, the scheduled reboot
        is cancelled. Mutually exclusive with C(save); save in M(lemchenet.edgeos.edgeos_confirm).
    type: int
  save_before:
    description:
      - Run C(save) before committing, so the boot configuration (and so the rollback target of
        C(confirm_timeout)) equals the active configuration from before this change.
      - Defaults to C(true) with C(confirm_timeout), C(false) otherwise.
    type: bool
  backup_options:
    description:
      - This is a dict object containing configurable options related to backup file path.
        The value of this option is read only when C(backup) is set to I(yes), if C(backup) is set
        to I(no) this option will be silently ignored.
    suboptions:
      filename:
        type: str
        description:
          - The filename to be used to store the backup configuration. If the filename
            is not given it will be generated based on the hostname, current time and date
            in format defined by <hostname>_config.<current-date>@<current-time>
      dir_path:
        description:
          - This option provides the path ending with directory name in which the backup
            configuration file will be stored. If the directory does not exist it will be first
            created and the filename is either the value of C(filename) or default filename
            as described in C(filename) options description. If the path value is not given
            in that case a I(backup) directory will be created in the current working directory
            and backup configuration will be copied in C(filename) within I(backup) directory.
        type: path
    type: dict
'''

EXAMPLES = """
- name: Load a set/delete script with commit-confirm
  lemchenet.edgeos.edgeos_config:
    src: edge/edgerouter4/config.sh
    confirm_timeout: 10
  register: router

- name: Keep it (after your checks)
  lemchenet.edgeos.edgeos_confirm:
  when: router.confirm_pending | default(false)

- name: Configure the remote device
  lemchenet.edgeos.edgeos_config:
    lines:
      - set system host-name {{ inventory_hostname }}
      - set service lldp
      - delete service dhcp-server

- name: Backup and load from file
  lemchenet.edgeos.edgeos_config:
    src: edgeos.cfg
    backup: true

- name: Configurable backup path
  lemchenet.edgeos.edgeos_config:
    src: edgeos.cfg
    backup: true
    backup_options:
      filename: backup.cfg
      dir_path: /home/user
"""

RETURN = """
compare:
  description: The device's C(compare) output for the loaded session (the change)
  returned: when the session held a change
  type: str
confirm_pending:
  description: A commit-confirm now waits for M(lemchenet.edgeos.edgeos_confirm)
  returned: when committed with confirm_timeout
  type: bool
confirm_timeout:
  description: Minutes until the rollback reboot
  returned: when committed with confirm_timeout
  type: int
commands:
  description: The list of configuration commands sent to the device
  returned: always
  type: list
  sample: ['...', '...']
backup_path:
  description: The full path to the backup file
  returned: when backup is yes
  type: str
  sample: /playbooks/ansible/backup/edgeos_config.2016-07-16@22:28:34
"""

from ansible.module_utils._text import to_native
from ansible.module_utils.basic import AnsibleModule
from ansible_collections.ansible.netcommon.plugins.module_utils.network.common.config import NetworkConfig
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.edgeos import load_config, get_config, run_commands, confirm_pending


DEFAULT_COMMENT = 'configured by edgeos_config'
SET_CMD = 'set '
DELETE_CMD = 'delete '


def strip_comments(config):
    """Drop blank lines and '#' comments, so a sourced set/delete script (config.sh) loads as is."""
    # rstrip only: bracket format needs its indentation.
    return '\n'.join(l.rstrip() for l in config.splitlines() if l.strip() and not l.strip().startswith('#'))


def config_to_commands(config):
    config = strip_comments(config)
    set_format = config.lstrip().startswith(SET_CMD) or config.lstrip().startswith(DELETE_CMD)
    if set_format:
        # One command per line, kept verbatim and in order (NetworkConfig would re-indent and dedupe).
        return [line.strip() for line in config.split('\n')]

    candidate = NetworkConfig(indent=4, contents=config)
    candidate = [c.line for c in candidate.items]
    commands = list()
    # this filters out less specific lines
    for item in candidate:
        for index, entry in enumerate(commands):
            if item.startswith(entry):
                del commands[index]
                break
        commands.append(item)

    return [SET_CMD + cmd.replace(' {', '') for cmd in commands]


def get_candidate(module):
    contents = module.params['src'] or module.params['lines']

    if module.params['lines']:
        contents = '\n'.join(contents)

    return config_to_commands(contents)


def check_command(module, command):
    """Tests against a command line to be valid otherwise raise errors

    Error on uneven single quote which breaks ansible waiting for further input. Ansible
    will handle even single quote failures correctly.

    :param command: the command line from current or new config
    :type command: string
    :raises ValueError:
      * if contains odd number of single quotes
    :return: command string unchanged
    :rtype: string
    """
    if command.count("'") % 2 != 0:
        module.fail_json(msg="Unmatched single (') quote found in command: " + command)

    return command


def diff_config(module, commands, config):
    config = [to_native(check_command(module, c)) for c in config.splitlines()]

    updates = list()
    visited = set()
    delete_commands = [line for line in commands if line.startswith(DELETE_CMD)]

    for line in commands:
        item = to_native(check_command(module, line))

        if item.startswith(SET_CMD):

            if item not in config:
                updates.append(line)

            # If there is a corresponding delete command in the desired config, make sure to append
            # the set command even though it already exists in the running config
            else:
                ditem = item.replace(SET_CMD, DELETE_CMD, 1)
                for line in delete_commands:
                    if ditem.startswith(line):
                        updates.append(item)

        elif item.startswith(DELETE_CMD):
            if not config:
                updates.append(line)
            else:
                item = item.replace(DELETE_CMD, SET_CMD, 1)
                for entry in config:
                    if entry.startswith(item) and line not in visited:
                        updates.append(line)
                        visited.add(line)

        else:
            raise ValueError('line must start with either `set` or `delete`')

    return list(updates)


def run(module, result):
    # get the current active config from the node or passed in via
    # the config param
    config = module.params['config'] or get_config(module)

    # create the candidate config object from the arguments
    candidate = get_candidate(module)
    for line in candidate:
        if not (line.startswith(SET_CMD) or line.startswith(DELETE_CMD)):
            module.fail_json(msg='line must start with either `set` or `delete`: %s' % line)
        check_command(module, line)

    # create loadable config that includes only the configuration updates
    if module.params['match'] == 'none':
        commands = candidate
    else:
        commands = diff_config(module, candidate, config)

    result['commands'] = commands

    commit = not module.check_mode
    confirm_timeout = module.params['confirm_timeout']
    save_before = module.params['save_before']
    if save_before is None:
        save_before = bool(confirm_timeout)

    if commands:
        diff = load_config(module, commands, commit=commit, comment=module.params['comment'],
                           confirm_timeout=confirm_timeout, save_before=save_before)
        # match=line can send lines the device already has; the device's compare is the truth.
        if diff is not None:
            result['changed'] = True
            result['compare'] = diff
            if module._diff:
                result['diff'] = {'prepared': diff}
        if commit and confirm_timeout and diff is not None:
            result['confirm_pending'] = True
            result['confirm_timeout'] = confirm_timeout


def main():

    backup_spec = dict(
        filename=dict(),
        dir_path=dict(type='path')
    )
    spec = dict(
        src=dict(type='path'),
        lines=dict(type='list', elements='str'),

        match=dict(default='line', choices=['line', 'none']),

        comment=dict(default=DEFAULT_COMMENT),

        config=dict(),

        backup=dict(type='bool', default=False),
        backup_options=dict(type='dict', options=backup_spec),
        save=dict(type='bool', default=False),
        confirm_timeout=dict(type='int'),
        save_before=dict(type='bool'),
    )

    mutually_exclusive = [('lines', 'src'), ('save', 'confirm_timeout')]

    module = AnsibleModule(
        argument_spec=spec,
        mutually_exclusive=mutually_exclusive,
        supports_check_mode=True
    )

    warnings = list()

    result = dict(changed=False, warnings=warnings)

    confirm_timeout = module.params['confirm_timeout']
    if confirm_timeout is not None and not 1 <= confirm_timeout <= 60:
        module.fail_json(msg='confirm_timeout must be 1 to 60 minutes')
    if any((module.params['src'], module.params['lines'])) and confirm_pending(module):
        # EdgeOS commit-confirm with one pending says "Another confirm is pending" and commits anyway,
        # without a rollback of its own.
        if confirm_timeout:
            module.fail_json(msg='a commit-confirm is already pending on the device: confirm it or let it roll back first')
        warnings.append('a commit-confirm is pending on the device; this commit rolls back with it unless it is confirmed')

    if module.params['backup']:
        result['__backup__'] = get_config(module=module)

    if any((module.params['src'], module.params['lines'])):
        run(module, result)

    if module.params['save']:
        diff = run_commands(module, commands=['configure', 'compare saved'])[1]
        if diff != '[edit]':
            if 'commands' in result:
                result['commands'].append('save')
            if not module.check_mode:
                run_commands(module, commands=['save'])
            result['changed'] = True
        run_commands(module, commands=['exit'])

    module.exit_json(**result)


if __name__ == '__main__':
    main()
