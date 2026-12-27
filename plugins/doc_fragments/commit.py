# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type


class ModuleDocFragment(object):
    DOCUMENTATION = r'''
notes:
  - Requires C(connection=ansible.netcommon.network_cli).
  - A change is refused while a commit-confirm is pending on the device, so it can neither be rolled
    back with it nor save it.
  - Each task is a commit of its own. To change several resources in one commit, use O(commit=false)
    and pass the returned commands to M(lemchenet.edgeos.edgeos_config).
  - EdgeOS applies what it can of a commit that fails. The module then reads the device again. If part of the change is
    active, it fails with RV(ignore:half_applied) and leaves the rollback reboot of O(confirm_timeout) running.
  - Run one writer at a time against a device, for example with C(throttle=1).
  - Check mode loads the commands, returns the device's C(compare) and discards the session.
options:
  commit:
    description:
      - With V(false), only compute and return RV(ignore:commands). Nothing is loaded, and the task reports no change.
    type: bool
    default: true
  comment:
    description: Commit comment.
    type: str
    default: configured by lemchenet.edgeos
  confirm_timeout:
    description:
      - Commit with C(commit-confirm) and this many minutes (1 to 60) before the device reboots into its
        saved configuration. Run M(lemchenet.edgeos.edgeos_confirm) to keep the change.
    type: int
  save_before:
    description:
      - Run C(save) before committing. Defaults to V(true) with O(confirm_timeout), V(false) otherwise.
    type: bool
  require_saved:
    description:
      - Refuse to commit when the running configuration is not the saved one, for example after a commit that failed
        halfway. In check mode, only report it.
      - Use it with O(save_before=false). It is checked first, so O(save_before) has nothing left to save.
    type: bool
    default: false
    version_added: 2.4.0
  save:
    description:
      - Save the configuration, also when nothing had to change. Not with O(confirm_timeout).
    type: bool
    default: false
'''
