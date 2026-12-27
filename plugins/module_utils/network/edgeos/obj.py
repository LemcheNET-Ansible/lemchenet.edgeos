# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""One declared object per task: a rule set, an interface, the SSH service."""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import copy
import re
import shlex

from ansible.module_utils.common.text.converters import to_native
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import purge, tree
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.declare import (
    apply, commit_spec, running_tree)
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.fields import (
    MASK, Context, interface_path, interfaces, name_fields, read_fields, write_fields)

# Nodes without an option of their own whose value is a secret, such as those of site-to-site tunnels.
SECRET_NODE = re.compile(r'password|passphrase|secret|(^|-)key$|^md5$|^community$')


def other_secrets(node, prefix, ctx):
    for word, sub in node.items():
        if SECRET_NODE.search(word):
            for value in sub:
                if value and not sub[value]:
                    ctx.secret(prefix + (word,), value)
        other_secrets(sub, prefix + (word,), ctx)


def refuse_masked(ctx):
    if any(MASK in word for path in ctx.declared for word in path):
        raise ValueError('a declared value holds %s: it was copied from a result in which Ansible masked a secret' % MASK)


class Object(object):
    """path: the words of the node. '{name}' is the value of the key option name, and '@interface' stands for the
    words of that interface. An object without keys is there once. removable=False: there is no state absent."""

    def __init__(self, path, title, keys=None, removable=True, bindings=None, note=None, example=None, added='2.0.0',
                 **fields):
        self.words = path.split()
        self.title = title
        self.keys = keys or {}
        self.removable = removable
        self.bindings = bindings
        self.note = note
        self.added = added
        self.example = example or {}
        self.fields = name_fields(fields)

    def argument_spec(self):
        spec = commit_spec()
        for name, field in self.keys.items():
            spec[name] = dict(field.spec(), required=True)
        for name, field in self.fields.items():
            spec[name] = field.spec()
        if self.bindings:
            spec['interfaces'] = self.bindings.spec()
        spec['allow_empty'] = dict(type='bool', default=False)
        spec['stage'] = dict(type='bool', default=False)
        spec['state'] = dict(default='present', choices=['present', 'absent'] if self.removable else ['present'])
        return spec

    def path(self, values):
        path = ()
        for word in self.words:
            if word.startswith('{'):
                path += (to_native(values[word[1:-1]]),)
            elif word.startswith('@'):
                path += interface_path(values[word[1:]])
            else:
                path += (word,)
        return path

    def found(self, running):
        """(key values, path) of every object of this type on the device."""
        level = [({}, ())]
        for word in self.words:
            step = []
            for keys, path in level:
                node = tree.get_path(running, path) or {}
                if word.startswith('{'):
                    name = word[1:-1]
                    step += [(dict(keys, **{name: self.keys[name].convert(child)}), path + (child,)) for child in node]
                elif word.startswith('@'):
                    step += [(dict(keys, **{word[1:]: name}), where) for name, where, dummy in interfaces(node)
                             if not name.startswith('pppoe')]
                elif word in node:
                    step.append((keys, path + (word,)))
            level = step
        return level

    def write(self, running, result, values, ctx):
        """Write the options into result. The bindings are separate: they can name an interface declared later."""
        path = self.path(values)
        tree.add_path(result, path)
        if self.keys:
            ctx.declared.append(path)
        node = tree.get_path(result, path)
        write_fields(self.fields, node, values, path, ctx, False)
        if not node and not self.keys and tree.get_path(running, path) is None:
            tree.take(result, path)

    def bind(self, result, values, ctx):
        if self.bindings and values.get('interfaces') is not None:
            self.bindings.write(result, self.path(values)[-1], values['interfaces'], ctx)

    def present(self, running, values, ctx):
        result = copy.deepcopy(running)
        self.write(running, result, values, ctx)
        self.bind(result, values, ctx)
        refuse_masked(ctx)
        return tree.changes(running, result, ctx.singles)

    def absent(self, running, values):
        path = self.path(values)
        if tree.get_path(running, path) is None:
            return []
        result = copy.deepcopy(running)
        if self.bindings:
            for dummy, dummy2, where in list(self.bindings.find(result, path[-1])):
                self.bindings.unbind(result, where, path[-1])
        # Not the parents, even if this leaves them empty.
        del tree.get_path(result, path[:-1])[path[-1]]
        return tree.changes(running, result, ())

    def gather(self, running, rest, ctx):
        """The objects on the device as options. Takes what they cover out of rest."""
        items = []
        for keys, path in self.found(running):
            node = tree.get_path(rest, path)
            values = dict(keys)
            if node is not None:
                values.update(read_fields(self.fields, node, path, ctx))
            if self.bindings:
                bound = self.bindings.read(rest, running, path[-1])
                if bound:
                    values['interfaces'] = bound
            if not node and tree.get_path(rest, path) is not None:
                tree.take(rest, path)
            if values or self.keys:
                items.append(values)
        return items


def object_spec(obj):
    """Only the options that describe the object, not how to commit it."""
    other = set(commit_spec()) | set(['allow_empty', 'stage', 'state'])
    return dict((name, option) for name, option in obj.argument_spec().items() if name not in other)


def present_all(running, items, ctx, ignore=(), remove=False):
    """Many objects at once. items holds (label, Object, options). Returns the commands, and the highest nodes on the
    device that are neither declared nor under a path in ignore. remove=True removes those as well."""
    result, seen = copy.deepcopy(running), set()
    for label, obj, values in items:
        path = obj.path(values)
        if path in seen:
            raise ValueError('%s: declared twice' % label)
        seen.add(path)
        try:
            obj.write(running, result, values, ctx)
        except ValueError as exc:
            raise ValueError('%s: %s' % (label, to_native(exc)))
    for label, obj, values in items:
        try:
            obj.bind(result, values, ctx)
        except ValueError as exc:
            raise ValueError('%s: %s' % (label, to_native(exc)))
    refuse_masked(ctx)
    declared = {}
    for path in ctx.declared + ctx.kept:
        tree.add_path(declared, path)
    for path in ignore:
        node = tree.get_path(result, path)
        if node is not None:
            tree.add_path(declared, path)
            tree.merge(tree.get_path(declared, path), node)
    # Compared with the result, not the device: what a declaration replaces is not undeclared.
    extra = list(purge.undeclared(result, declared))
    if remove:
        for path in extra:
            del tree.get_path(result, path[:-1])[path[-1]]
    return tree.changes(running, result, ctx.singles), extra


def groups_last(commands):
    """(commands for this commit, commands for the next one). EdgeOS cleans up deleted firewall groups after each rule set
    it updates. With several of both in one commit, the second clean-up finds the groups gone and the commit fails halfway.
    So a firewall group is only deleted in a commit that does nothing else."""
    groups = [line for line in commands if line.startswith('delete firewall group') and len(shlex.split(line)) <= 5]
    if len(groups) == len(commands):
        return commands, []
    return [line for line in commands if line not in groups], groups


def gather_all(objects, running, wanted=None):
    """{type: [options]}, what no type covers, and the context with the secrets."""
    rest, ctx, found = copy.deepcopy(running), Context(), {}
    for name, obj in objects.items():
        items = obj.gather(running, rest, ctx)
        if items and (not wanted or name in wanted):
            found[name] = items
    other_secrets(rest, (), ctx)
    return found, rest, ctx


def secrets_near(objects, running, paths):
    """The secrets on the device in the parts of the configuration that the paths are in. Only those: a secret can be
    an everyday word, and masking it in a rule's description would make the result wrong."""
    return set(value for secret, value in gather_all(objects, running)[2].found_secrets
               if any(path[:2] == secret[:len(path[:2])] for path in paths))


def hide_secrets(module, objects, running, commands):
    """Make Ansible mask the secrets that the commands or their compare can show."""
    secrets = secrets_near(objects, running, [tuple(line.split()[1:3]) for line in commands])
    module.no_log_values.update(secrets)
    return secrets


def run(module, obj, objects):
    if module.params['stage']:
        module.fail_json(msg='stage needs the action plugin of this collection: call the module by its full name')
    running = running_tree(module)
    values = module.params
    ctx = Context(values['allow_empty'])
    try:
        if values['state'] == 'absent':
            commands = obj.absent(running, values)
        else:
            commands = obj.present(running, values, ctx)
        declared = [tree.command('set', path) for path in ctx.declared + ctx.kept]
    except ValueError as exc:
        module.fail_json(msg=to_native(exc))
    secrets = hide_secrets(module, objects, running, commands)
    if not values['commit'] and any(secret in line for secret in secrets | set(module.no_log_values) if secret
                                    for line in commands):
        module.fail_json(msg='the commands hold a secret, which Ansible masks in results: '
                             'this change cannot be combined with commit=false')
    result = dict(changed=False, declared=declared)
    apply(module, commands, result)
    module.exit_json(**result)
