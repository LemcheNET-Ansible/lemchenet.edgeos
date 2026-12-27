# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""What is on the device but in no declaration."""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import re

from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import tree
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.fields import MASK


def collect(results):
    """The declared commands in registered results, including those of loops."""
    lines = []
    for result in results:
        if not isinstance(result, dict):
            raise ValueError('declared takes the registered results of declarative tasks')
        if result.get('failed') or result.get('skipped') or result.get('unreachable'):
            raise ValueError('a declarative task failed or was skipped, so what it declares is not known')
        if 'results' in result:
            lines += collect(result['results'])
        elif 'declared' in result:
            lines += result['declared']
        else:
            raise ValueError('a registered result holds no declaration: is it from a declarative module?')
    return lines


def matching(declared, word):
    """The declared subtrees for a word on the device. A masked word matches whatever its visible part fits."""
    found = [declared[word]] if word in declared else []
    for other, sub in declared.items():
        if MASK in other and re.match('.*'.join(re.escape(part) for part in other.split(MASK)) + r'\Z', word, re.S):
            found.append(sub)
    return found


def undeclared(running, declared, prefix=()):
    """The highest nodes that no declaration mentions."""
    for word, sub in running.items():
        found = matching(declared, word)
        if not found:
            yield prefix + (word,)
            continue
        merged = {}
        for other in found:
            tree.merge(merged, other)
        yield from undeclared(sub, merged, prefix + (word,))


def in_scope(running, declared, scopes):
    paths = []
    for scope in scopes:
        if not tree.get_path(declared, scope):
            raise ValueError('%s: nothing is declared here, so everything would be removed' % ' '.join(scope))
        node = tree.get_path(running, scope)
        if node:
            paths += [path for path in undeclared(node, tree.get_path(declared, scope), scope) if path not in paths]
    return [path for path in paths if not any(path != other and path[:len(other)] == other for other in paths)]


def bindings(running, objects, paths):
    """Where the rule sets among the paths are bound: a bound rule set cannot be deleted."""
    found = []
    for obj in objects.values():
        if obj.bindings:
            for path in paths:
                if len(path) == 3 and path[:2] == ('firewall', obj.bindings.kind):
                    found += [where + (path[2],) for dummy, dummy2, where in obj.bindings.find(running, path[2])]
    return [path for path in found if not any(path[:len(other)] == other for other in paths)]
