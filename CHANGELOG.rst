==============================
lemchenet.edgeos Release Notes
==============================

.. contents:: Topics

This changelog describes changes after version 2.4.0.

v3.1.0
======

Release Summary
---------------

BGP and prefix lists can be declared. Nothing else changed in the modules.

New Modules
-----------

- lemchenet.edgeos.edgeos_bgp - Declare the BGP router on EdgeOS
- lemchenet.edgeos.edgeos_policy_prefix_list - Declare an IPv4 prefix list on EdgeOS

v3.0.0
======

Release Summary
---------------

The first release from this repository. Versions 1 and 2 were private. The modules and their options are the same as in 2.4.0.

Breaking Changes / Porting Guide
--------------------------------

- The collection needs ansible-core 2.20 or later. Before, it allowed 2.15.

Bugfixes
--------

- All plugins - no longer use ``ansible.module_utils._text`` and ``ansible.module_utils.common._collections_compat``, which ansible-core 2.24 removes.
- edgeos_command, edgeos_config - give warnings with ``AnsibleModule.warn``. ansible-core 2.23 no longer takes them from the result of a module.
- edgeos_command, edgeos_config, edgeos_facts - fix broken links in the documentation.
- edgeos_facts - no longer return an empty list of warnings, for the same reason.
- edgeos_facts - no longer use ``ansible.module_utils.six``, which ansible-core deprecated.
