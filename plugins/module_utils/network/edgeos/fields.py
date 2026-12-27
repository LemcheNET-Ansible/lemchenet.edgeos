# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""What an option is on the device: how to write it into the configuration tree, and how to read it back.

Every field works on the tree of its parent node. A field without a path is the node with the option's own name,
underscores as hyphens. exact says what an option that is left out means: in a list entry it is removed, elsewhere
it is left alone.
"""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible.module_utils.common.text.converters import to_native
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import tree

ABSENT, NODE = 'absent', 'node'
MASK = '********'  # what Ansible puts in the place of a secret in a result


class Context(object):
    """What one run collects: the declared paths, nodes with a single value, and secrets on the device."""

    def __init__(self, allow_empty=False):
        self.allow_empty = allow_empty
        self.declared = []
        self.kept = []  # secrets that were left out: they stay, and edgeos_purge must know
        self.singles = set()
        self.found_secrets = []

    def secret(self, path, value):
        self.found_secrets.append((path, value))

    @property
    def secrets(self):
        return set(value for dummy, value in self.found_secrets)

    @property
    def secret_paths(self):
        return [path for path, dummy in self.found_secrets]

    def refuse_empty(self, value, prefix):
        if not value and not self.allow_empty:
            raise ValueError('%s: the list is empty, which would remove every entry; set allow_empty to do that'
                             % ' '.join(prefix))


class Field(object):
    type = 'str'
    added = None  # the version that added the option, if later than its module

    def __init__(self, help, path=None, **spec):
        self.help = help
        self.path = tuple(path.split()) if path else None
        self.extra = spec

    def named(self, name):
        """Called once with the option's name."""
        if self.path is None:
            self.path = (name.replace('_', '-'),)

    def spec(self):
        return dict(self.extra, type=self.type)

    def clear(self, node, prefix, ctx):
        """The option is left out where the declaration is exact."""
        if tree.get_path(node, self.path) is not None:
            tree.take(node, self.path)

    def left_out(self, node, prefix, ctx):
        """The option is left out of an object that is declared."""


def since(version, field):
    field.added = version
    return field


class Str(Field):
    """A node with one value. choice=True: the value is a node of its own, so a new one does not replace it.
    keep=True: never removed because it was left out, for secrets and what the device fills in itself.
    replaces: another node that must not be there together with this one."""

    def __init__(self, help, path=None, choice=False, keep=False, replaces=None, **spec):
        super(Str, self).__init__(help, path, **spec)
        self.choice = choice
        self.keep = keep
        self.replaces = replaces

    def clear(self, node, prefix, ctx):
        if not self.keep:
            super(Str, self).clear(node, prefix, ctx)

    def left_out(self, node, prefix, ctx):
        if self.keep and tree.get_path(node, self.path):
            ctx.kept.append(prefix + self.path + (MASK,))

    def write(self, node, value, prefix, ctx, exact):
        if self.replaces and self.replaces in node:
            tree.take(node, (self.replaces,))
        path, word = prefix + self.path, to_native(value)
        tree.add_path(node, self.path)
        parent = tree.get_path(node, self.path)
        parent_sub = parent.get(word, {})
        parent.clear()
        parent[word] = parent_sub
        ctx.declared.append(path + (word,))
        if not self.choice:
            ctx.singles.add(path)

    def convert(self, word):
        return word

    def read(self, node, prefix, ctx):
        found = tree.get_path(node, self.path)
        if not found or len(found) != 1 or any(found.values()):
            return None
        value = self.convert(list(found)[0])
        if value is not None:
            tree.take(node, self.path)
        return value


class Int(Str):
    type = 'int'

    def convert(self, word):
        return int(word) if word.isdigit() and str(int(word)) == word else None


class Secret(Str):
    """A value that is never shown, and never removed because it was left out."""

    def __init__(self, help, path=None, **spec):
        super(Secret, self).__init__(help, path, keep=True, no_log=True, **spec)

    def read(self, node, prefix, ctx):
        value = super(Secret, self).read(node, prefix, ctx)
        if value:
            ctx.secret(prefix + self.path, value)


class Bool(Field):
    """on and off: the word that means true or false, NODE for a node without a value, ABSENT for no node."""
    type = 'bool'
    on, off = 'enable', 'disable'

    def write(self, node, value, prefix, ctx, exact):
        word = self.on if value else self.off
        if word == ABSENT:
            self.clear(node, prefix, ctx)
        elif word == NODE:
            tree.add_path(node, self.path)
            ctx.declared.append(prefix + self.path)
        else:
            tree.add_path(node, self.path)
            parent = tree.get_path(node, self.path)
            parent.clear()
            parent[word] = {}
            ctx.singles.add(prefix + self.path)
            ctx.declared.append(prefix + self.path + (word,))

    def read(self, node, prefix, ctx):
        found = tree.get_path(node, self.path)
        for value, word in ((True, self.on), (False, self.off)):
            if word != ABSENT and found == ({} if word == NODE else {word: {}}):
                tree.take(node, self.path)
                return value


class Flag(Bool):
    on, off = NODE, ABSENT


class NoFlag(Bool):
    """The device has a node that turns something off."""
    on, off = ABSENT, NODE


class TrueFalse(Bool):
    on, off = 'true', 'false'


class YesNo(Bool):
    on, off = 'yes', 'no'


class NotTrue(Bool):
    on, off = 'false', 'true'


class List(Field):
    """A node with several values."""
    type = 'list'

    def spec(self):
        return dict(self.extra, type='list', elements='str')

    def write(self, node, value, prefix, ctx, exact):
        path = prefix + self.path
        ctx.refuse_empty(value, path)
        words = [to_native(item) for item in value]
        have = tree.get_path(node, self.path) or {}
        self.clear(node, prefix, ctx)
        for word in words:
            tree.add_path(node, self.path + (word,))
            tree.get_path(node, self.path)[word] = have.get(word, {})
            ctx.declared.append(path + (word,))

    def read(self, node, prefix, ctx):
        found = tree.get_path(node, self.path)
        if not found or any(found.values()):
            return None
        tree.take(node, self.path)
        return list(found)


class Enabled(Field):
    """A list of the children that are set to enable. On the device disable means the same as nothing."""
    type = 'list'

    def spec(self):
        return dict(self.extra, type='list', elements='str')

    def write(self, node, value, prefix, ctx, exact):
        path = prefix + self.path
        ctx.refuse_empty(value, path)
        have = tree.get_path(node, self.path) or {}
        want = dict((word, sub) for word, sub in have.items() if word not in value and sub == {'disable': {}})
        want.update((to_native(word), {'enable': {}}) for word in value)
        self.clear(node, prefix, ctx)
        for word, sub in want.items():
            tree.add_path(node, self.path)
            tree.get_path(node, self.path)[word] = sub
            ctx.singles.add(path + (word,))
            ctx.declared.append(path + (word,) + tuple(sub))

    def read(self, node, prefix, ctx):
        found = tree.get_path(node, self.path)
        if not found or any(sub not in ({'enable': {}}, {'disable': {}}) for sub in found.values()):
            return None
        words = [word for word in found if 'enable' in found[word]]
        if not words:
            return None
        for word in words:
            tree.take(node, self.path + (word,))
        left = tree.get_path(node, self.path)
        if left:
            tree.take(node, self.path)
        return words


def name_fields(fields):
    for name, field in fields.items():
        field.named(name)
    return fields


def write_fields(fields, node, values, prefix, ctx, exact):
    for name, field in fields.items():
        value = values.get(name)
        if value is not None:
            field.write(node, value, prefix, ctx, exact)
        else:
            field.left_out(node, prefix, ctx)
            if exact:
                field.clear(node, prefix, ctx)
    # Set in the order of the options: EdgeOS refuses the name of an SNMP view or group that it does not know yet.
    for field in fields.values():
        if field.path and field.path[0] in node:
            node[field.path[0]] = node.pop(field.path[0])


def read_fields(fields, node, prefix, ctx):
    values = {}
    for name, field in fields.items():
        value = field.read(node, prefix, ctx)
        if value is not None:
            values[name] = value
    return values


class Dict(Field):
    """Options grouped under a node (path '' for the parent itself). match=True: always exact, since what is left
    behind in a match changes what the rule matches. presence=True: the node means something without options."""
    type = 'dict'

    def __init__(self, help, path=None, match=False, presence=False, **fields):
        super(Dict, self).__init__(help, path)
        self.fields = name_fields(fields)
        self.match = match
        self.presence = presence

    def spec(self):
        return dict(type='dict', options=dict((name, field.spec()) for name, field in self.fields.items()))

    def write(self, node, value, prefix, ctx, exact):
        tree.add_path(node, self.path)
        sub = tree.get_path(node, self.path)
        write_fields(self.fields, sub, value, prefix + self.path, ctx, exact or self.match)
        if self.presence:
            ctx.declared.append(prefix + self.path)
        elif not sub:
            tree.take(node, self.path)

    def left_out(self, node, prefix, ctx):
        sub = tree.get_path(node, self.path)
        for field in self.fields.values() if sub else ():
            field.left_out(sub, prefix + self.path, ctx)

    def clear(self, node, prefix, ctx):
        sub = tree.get_path(node, self.path)
        if sub is None:
            return
        for field in self.fields.values():
            field.clear(sub, prefix + self.path, ctx)
        if not sub:
            tree.take(node, self.path)

    def read(self, node, prefix, ctx):
        sub = tree.get_path(node, self.path)
        if sub is None:
            return None
        values = read_fields(self.fields, sub, prefix + self.path, ctx)
        if not sub and (values or self.presence):
            tree.take(node, self.path)
        return values if values or self.presence else None


class Table(Field):
    """A list of dictionaries, one per child of a node. item_key is the option that holds the child's name."""
    type = 'list'

    def __init__(self, help, path, item_key, key_help, key_type='str', secret_key=False, **fields):
        super(Table, self).__init__(help, path)
        self.key = item_key
        self.key_field = (Int if key_type == 'int' else Str)(key_help, required=True)
        if secret_key:
            self.key_field.extra['no_log'] = True
        self.secret_key = secret_key
        self.fields = name_fields(fields)

    def spec(self):
        options = dict((name, field.spec()) for name, field in self.fields.items())
        options[self.key] = self.key_field.spec()
        return dict(type='list', elements='dict', options=options)

    def write(self, node, value, prefix, ctx, exact):
        path = prefix + self.path
        ctx.refuse_empty(value, path)
        have = tree.get_path(node, self.path) or {}
        self.clear(node, prefix, ctx)
        for item in value:
            word = to_native(item[self.key])
            if tree.get_path(node, self.path + (word,)) is not None:
                raise ValueError('%s is declared twice' % ' '.join(path + (word,)))
            tree.add_path(node, self.path + (word,))
            sub = tree.get_path(node, self.path)[word] = have.get(word, {})
            ctx.declared.append(path + (word,))
            write_fields(self.fields, sub, item, path + (word,), ctx, True)

    def read(self, node, prefix, ctx):
        found = tree.get_path(node, self.path)
        if not found:
            return None
        if self.secret_key:
            for word in found:
                ctx.secret(prefix + self.path, word)
            tree.take(node, self.path)
            return None
        items = []
        for word in list(found):
            item = {self.key: self.key_field.convert(word)}
            item.update(read_fields(self.fields, found[word], prefix + self.path + (word,), ctx))
            items.append(item)
            if not found[word]:
                del found[word]
        if not found:
            tree.take(node, self.path)
        return items


# ---------------------------------------------------------------------------------------------------------------------
# Interfaces are named eth0 and bond0.4 in options, but are paths on the device.
# ---------------------------------------------------------------------------------------------------------------------

INTERFACE_TYPES = (('eth', 'ethernet'), ('bond', 'bonding'), ('br', 'bridge'), ('switch', 'switch'),
                   ('vtun', 'openvpn'), ('tun', 'tunnel'), ('wg', 'wireguard'), ('vti', 'vti'), ('lo', 'loopback'))


def interface_path(name):
    parent, dot, vif = name.partition('.')
    for start, kind in INTERFACE_TYPES:
        if parent == start == 'lo' or (parent.startswith(start) and parent[len(start):].isdigit()):
            if dot and not vif.isdigit():
                break
            return ('interfaces', kind, parent) + (('vif', vif) if dot else ())
    raise ValueError('%s: not an interface name this module knows (%s)'
                     % (name, ', '.join(start + 'N' for start, dummy in INTERFACE_TYPES if start != 'lo')))


def interfaces(root):
    """(name, path, node) of the interfaces, VLANs and PPPoE units on the device."""
    for kind, names in root.get('interfaces', {}).items():
        for name, node in names.items():
            path = ('interfaces', kind, name)
            places = [(name, path, node)]
            places += [(name + '.' + vif, path + ('vif', vif), sub) for vif, sub in node.get('vif', {}).items()]
            for label, where, sub in places:
                yield label, where, sub
                for unit, session in sub.get('pppoe', {}).items():
                    yield 'pppoe' + unit, where + ('pppoe', unit), session


def existing_path(root, name):
    """As interface_path, also for a PPPoE unit: its name does not say which interface it is on."""
    if not (name.startswith('pppoe') and name[5:].isdigit()):
        return interface_path(name)
    for label, path, dummy in interfaces(root):
        if label == name:
            return path
    raise ValueError('%s is not on the device: declare it with edgeos_interface_pppoe first' % name)


class Bindings(object):
    """Where a rule set is bound: 'interfaces <type> <name> [vif N] firewall <direction> <kind> <rule set>'."""
    type = 'list'

    def __init__(self, kind, directions):
        self.kind = kind
        self.directions = directions
        self.help = ('Interfaces the rule set is bound to. A complete list: other bindings of this rule set are removed. '
                     'A binding to another rule set in the same place is replaced.')
        self.fields = dict(
            interface=Str('Interface, such as V(eth0), V(bond0.4) or V(pppoe0).', required=True),
            direction=Str('V(in) and V(out) are for forwarded packets, V(local) for packets to the router itself.'
                          if 'local' in directions else 'Direction of the forwarded packets.',
                          required=True, choices=directions))

    def spec(self):
        return dict(type='list', elements='dict',
                    options=dict((name, field.spec()) for name, field in self.fields.items()))

    def find(self, root, ruleset):
        for label, where, node in interfaces(root):
            for direction in self.directions:
                path = ('firewall', direction, self.kind)
                if ruleset in (tree.get_path(node, path) or {}):
                    yield label, direction, where + path

    def write(self, root, ruleset, value, ctx):
        if not value:
            ctx.refuse_empty(value, ('interfaces',))
        wanted = [existing_path(root, item['interface']) + ('firewall', item['direction'], self.kind) for item in value]
        for dummy, dummy2, path in list(self.find(root, ruleset)):
            if path not in wanted:
                self.unbind(root, path, ruleset)
        for path in wanted:
            tree.add_path(root, path)
            parent = tree.get_path(root, path)
            parent.clear()
            parent[ruleset] = {}
            ctx.singles.add(path)
            ctx.declared.append(path + (ruleset,))

    @staticmethod
    def unbind(root, path, ruleset):
        # Only the value: an empty node harms nothing, while deleting a parent could take another binding with it.
        del tree.get_path(root, path)[ruleset]

    def read(self, root, original, ruleset):
        items = []
        for label, direction, path in self.find(original, ruleset):
            items.append(dict(interface=label, direction=direction))
            tree.take(root, path)
        return items or None
