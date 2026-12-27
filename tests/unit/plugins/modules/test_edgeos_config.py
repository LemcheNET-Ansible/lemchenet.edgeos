# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lemchenet.edgeos.plugins.modules import edgeos_config

SCRIPT = """# edge/edgerouter4/config.sh style: comments first
#
set firewall group address-group HOST_CONTROLLER description 'The controller'

  # indented comment
delete firewall name LAN_IN rule 66
set firewall group address-group HOST_CONTROLLER address 192.0.2.53
"""

RUNNING = """set firewall group address-group HOST_CONTROLLER description 'The controller'
set firewall name WAN_IN rule 10 action accept
set firewall name WAN_IN rule 20 action drop"""


class Module(object):
    def fail_json(self, **kwargs):
        raise AssertionError(kwargs)


def test_comments_and_blank_lines_are_dropped_in_order():
    assert edgeos_config.config_to_commands(SCRIPT) == [
        "set firewall group address-group HOST_CONTROLLER description 'The controller'",
        "delete firewall name LAN_IN rule 66",
        "set firewall group address-group HOST_CONTROLLER address 192.0.2.53",
    ]


def test_bracket_format_still_converts():
    assert edgeos_config.config_to_commands("system {\n    host-name router1\n}") == ['set system host-name router1']


def test_diff_skips_present_lines_and_absent_deletes():
    cmds = edgeos_config.config_to_commands(SCRIPT)
    assert edgeos_config.diff_config(Module(), cmds, RUNNING) == [
        "set firewall group address-group HOST_CONTROLLER address 192.0.2.53",
    ]


def test_diff_resends_sets_under_a_deleted_subtree():
    cmds = ["delete firewall name WAN_IN", "set firewall name WAN_IN rule 10 action accept"]
    assert edgeos_config.diff_config(Module(), cmds, RUNNING) == cmds
