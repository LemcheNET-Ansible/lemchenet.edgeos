#
# Copyright 2018 Red Hat Inc.
#
# This file is part of Ansible
#
# Ansible is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Ansible is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Ansible.  If not, see <http://www.gnu.org/licenses/>.
#
from __future__ import (absolute_import, division, print_function)
__metaclass__ = type

import os

from ansible.errors import AnsibleError
from ansible.module_utils.common.text.converters import to_text
from ansible_collections.ansible.netcommon.plugins.action.network import ActionModule as ActionNetworkModule


class ActionModule(ActionNetworkModule):

    def run(self, tmp=None, task_vars=None):
        del tmp  # tmp no longer has any effect

        self._config_module = True

        if self._play_context.connection.split('.')[-1] != 'network_cli':
            return {'failed': True, 'msg': 'Connection type %s is not valid for this module. Must use fully qualified'
                                           ' name of network_cli connection type.' % self._play_context.connection}

        return super(ActionModule, self).run(task_vars=task_vars)

    def _handle_src_option(self, convert_data=True):
        """Pass the src file to the module as it is, without Jinja2.

        Upstream templated src (deprecated in ansible.netcommon). A set/delete script is plain text;
        template it first with ansible.builtin.template if it needs variables.
        """
        src = self._task.args.get('src')
        working_path = self._get_working_path()
        if os.path.isabs(src):
            source = src
        else:
            source = (self._loader.path_dwim_relative(working_path, 'files', src)
                      or self._loader.path_dwim_relative(working_path, 'templates', src))
        if not source or not os.path.exists(source):
            raise AnsibleError('path specified in src not found: %s' % src)
        try:
            with open(source, 'r') as f:
                self._task.args['src'] = to_text(f.read())
        except IOError as e:
            raise AnsibleError('unable to load src file {0}: {1}'.format(source, e.strerror))
