# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""The EdgeOS configuration as a tree, and the set/delete commands between two trees.

A tree is nested dicts, one level per word of a configuration path; a leaf is an empty dict.
"firewall name WAN_IN default-action drop" is
{'firewall': {'name': {'WAN_IN': {'default-action': {'drop': {}}}}}}.
"""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import re
import shlex

from ansible.module_utils.common.text.converters import to_native

BARE = re.compile(r'^[A-Za-z0-9_./:@,+=-]+$')
# A quote ends the quoting, and '?' and control characters are keys to the device's shell.
UNSAFE = re.compile(r"['?\x00-\x1f\x7f]")


def add_path(tree, path):
    for word in path:
        tree = tree.setdefault(word, {})


def get_path(tree, path):
    """The subtree at path, or None if the tree doesn't have it."""
    for word in path:
        if word not in tree:
            return None
        tree = tree[word]
    return tree


def take(node, path):
    """Remove path from node, with the parents that this leaves empty."""
    if len(path) > 1:
        take(node[path[0]], path[1:])
        if node[path[0]]:
            return
    del node[path[0]]


def merge(target, source):
    for word, sub in source.items():
        merge(target.setdefault(word, {}), sub)


def parse_commands(text):
    """Tree from the output of 'show configuration commands'."""
    tree = {}
    pending = ''
    for line in text.splitlines():
        pending = pending + '\n' + line if pending else line
        try:
            words = shlex.split(to_native(pending))
        except ValueError:
            continue  # a quoted value that runs over several lines
        pending = ''
        if not words:
            continue
        if words[0] != 'set':
            raise ValueError('unexpected line in the device configuration: %s' % line)
        add_path(tree, words[1:])
    if pending:
        raise ValueError('unterminated quote in the device configuration')
    return tree


def from_data(data, path=()):
    """Tree from declared data: a dict is child nodes, a list is several values, a scalar one value."""
    where = ' '.join(path) or 'config'
    if data is None:
        return {}
    if isinstance(data, bool):
        raise ValueError('%s: boolean value; quote it in YAML ("enable", "disable", "on", "off")' % where)
    tree = {}
    if isinstance(data, dict):
        for key, value in data.items():
            word = to_native(key)
            tree[word] = from_data(value, path + (word,))
    elif isinstance(data, (list, tuple)):
        for item in data:
            if item is None or isinstance(item, (bool, dict, list, tuple)):
                raise ValueError('%s: a list may only hold strings and numbers' % where)
            tree[to_native(item)] = {}
    else:
        tree[to_native(data)] = {}
    return tree


def to_data(tree):
    """The reverse of from_data, in the shortest form."""
    if not tree:
        return {}
    if not any(tree.values()):
        words = sorted(tree)
        return words[0] if len(words) == 1 else words
    return dict((word, to_data(sub)) for word, sub in tree.items())


def leaf_paths(tree, prefix=()):
    for word, sub in tree.items():
        path = prefix + (word,)
        if sub:
            yield from leaf_paths(sub, path)
        else:
            yield path


def quote(word):
    return word if BARE.match(word) else "'%s'" % word


def command(verb, path):
    words = [verb]
    for word in path:
        if UNSAFE.search(word):
            raise ValueError("cannot send a value with a quote, '?' or control character: %s" % ' '.join(path))
        words.append(quote(word))
    return ' '.join(words)


def _deletes(have, want, prefix):
    """Delete the highest node that has nothing declared, so no empty parents stay behind."""
    for word in have:
        if word not in want:
            yield command('delete', prefix + (word,))
        else:
            yield from _deletes(have[word], want[word], prefix + (word,))


def _sets(have, want, prefix):
    for word, sub in want.items():
        path = prefix + (word,)
        if sub:
            yield from _sets(have.get(word, {}), sub, path)
        elif word not in have:
            yield command('set', path)


def changes(have, want, singles):
    """Commands from one tree to another. A set replaces the value of a node in singles, so it needs no delete."""
    def deletes(have, want, prefix):
        for word in have:
            if word in want:
                yield from deletes(have[word], want[word], prefix + (word,))
            elif not (want and prefix in singles):
                yield command('delete', prefix + (word,))
    return list(deletes(have, want, ())) + list(_sets(have, want, ()))


def covered(path, others):
    return any(path[:len(other)] == other for other in others)


def diff(running, desired, replace, absent, present=()):
    """Commands that make each path in replace equal to desired, add each path in present and remove
    each path in absent.

    Nothing else is touched. Deletes come before sets.
    """
    for path in replace:
        if get_path(desired, path) is None:
            raise ValueError('%s is in replace but not declared in config; list it in absent to remove it'
                             % ' '.join(path))
    for leaf in leaf_paths(desired):
        if not covered(leaf, replace):
            raise ValueError('%s is declared in config but not covered by replace' % ' '.join(leaf))
    for path in absent:
        if get_path(desired, path) is not None:
            raise ValueError('%s is in absent but declared in config' % ' '.join(path))

    for path in present:
        if covered(path, absent):
            raise ValueError('%s is both in present and absent' % ' '.join(path))
        if covered(path, replace) and get_path(desired, path) is None:
            raise ValueError('%s is in present but under a replace path that does not declare it' % ' '.join(path))

    # A second delete of the same node fails on the device: skip what another delete already removes.
    deletes = []
    removed = []
    for path in sorted(absent, key=len):
        if not covered(path, removed) and not covered(path, replace):
            removed.append(path)
            if get_path(running, path) is not None:
                deletes.append(command('delete', path))
    sets = [command('set', path) for path in present
            if not covered(path, replace) and get_path(running, path) is None]
    # Shortest first, so a path nested in another replace path is handled once.
    done = []
    for path in sorted(replace, key=len):
        if covered(path, done):
            continue
        done.append(path)
        have = get_path(running, path)
        want = get_path(desired, path)
        if have is None:
            sets.extend(_sets({}, want, path) if want else [command('set', path)])
        else:
            deletes.extend(_deletes(have, want, path))
            sets.extend(_sets(have, want, path))
    # The same path may have been asked for twice.
    return deletes + [line for i, line in enumerate(sets) if line not in sets[:i]]
