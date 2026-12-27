# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Operational commands: safe arguments, and parsers for their output."""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import re

# No leading '-', so a value can't be an option, and nothing a shell reads as more than a word.
HOST = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_.:-]*\Z|^::[0-9a-fA-F:.]*\Z')
SHOW = re.compile(r'^[a-z0-9][A-Za-z0-9_.:/@+-]*( [A-Za-z0-9_.:/@+-]+)*\Z')
# These print the configuration with its secrets, or never end.
REFUSED = ('configuration', 'tech-support', 'journal', 'history')


def host(value):
    if not HOST.match(value):
        raise ValueError('not a host name or address: %s' % value)
    return value


def show_command(value):
    if not SHOW.match(value):
        raise ValueError('not a show command: %s' % value)
    if value.split()[0] in REFUSED:
        raise ValueError('show %s is not supported: it can print secrets or not end. For the configuration use '
                         'edgeos_gather' % value.split()[0])
    return 'show ' + value


def number(word):
    return int(word) if word.isdigit() else word


def parse_ping(text):
    match = re.search(r'(\d+) packets transmitted, (\d+) received.*?([\d.]+)% packet loss', text)
    if not match:
        return None
    found = dict(sent=int(match.group(1)), received=int(match.group(2)), loss_percent=float(match.group(3)))
    match = re.search(r'= ([\d.]+)/([\d.]+)/([\d.]+)(?:/[\d.]+)? ms', text)
    if match:
        found['rtt'] = dict(zip(('min', 'avg', 'max'), (float(value) for value in match.groups())))
    return found


def parse_traceroute(text):
    hops = []
    for line in text.splitlines():
        match = re.match(r'\s*(\d+)\s+(.*)', line)
        if not match:
            continue
        rest = match.group(2)
        address = re.search(r'(?:^|\s)([0-9a-fA-F]*[.:][0-9a-fA-F.:]*)(?=\s|$)', rest)
        times = re.findall(r'([\d.]+)\s+ms', rest)
        address = address.group(1) if address and address.group(1) not in times else None
        hops.append(dict(hop=int(match.group(1)), address=address, rtt=[float(value) for value in times]))
    return hops


def columns(text, header):
    """The lines under the line of dashes that follows the header, cut where the dashes start."""
    lines = text.splitlines()
    for i, line in enumerate(lines[:-1]):
        if line.startswith(header) and re.match(r'^[- ]+$', lines[i + 1]):
            starts = [match.start() for match in re.finditer('-+', lines[i + 1])]
            for row in lines[i + 2:]:
                if not row.strip():
                    return
                yield [row[a:b].strip() for a, b in zip(starts, starts[1:] + [None])]
            return


def parse_version(text):
    names = {'Version': 'version', 'Build ID': 'build_id', 'Build on': 'build_on', 'HW model': 'model',
             'HW S/N': 'serial', 'Uptime': 'uptime'}
    pairs = (line.split(':', 1) for line in text.splitlines() if ':' in line)
    return dict((names[key.strip()], value.strip()) for key, value in pairs if key.strip() in names)


def parse_arp(text):
    entries = []
    for line in text.splitlines():
        words = line.split()
        if len(words) < 3 or words[0] == 'Address':
            continue
        complete = '(incomplete)' not in words
        entries.append(dict(address=words[0], interface=words[-1], complete=complete,
                            mac=words[2] if complete else None))
    return entries


def parse_interfaces(text):
    found = {}
    states = {'u': 'up', 'D': 'down', 'A': 'admin down'}
    current = None
    for line in text.splitlines():
        match = re.match(r'^(\S+)\s+(\S+)\s+([uDA])/([uDA])\s*(.*)$', line)
        if match:
            name, address, state, link, description = match.groups()
            current = found[name] = dict(addresses=[] if address == '-' else [address], state=states[state],
                                         link=states[link], description=description.strip())
        elif current and re.match(r'^\s+\S+/\d+\s*$', line):
            current['addresses'].append(line.strip())
    return found


def parse_ntp(text):
    marks = {'*': 'selected', '+': 'candidate', '-': 'outlier', 'x': 'falseticker', '#': 'backup', 'o': 'pps'}
    peers = []
    for line in text.splitlines():
        words = line[1:].split()
        if len(words) != 10 or words[1] == 'refid':
            continue
        peers.append(dict(remote=words[0], refid=words[1], stratum=number(words[2]), status=marks.get(line[0]),
                          reach=words[6], delay=float(words[7]), offset=float(words[8]), jitter=float(words[9])))
    return peers


def parse_routes(text):
    """One entry per next hop of an IPv4 route."""
    routes = []
    last = None
    first_hop = re.compile(r'^([A-Z][A-Za-z0-9 ]{0,4}?)\s*([*> p]*)\s+(\d+\.\d+\.\d+\.\d+/\d+)\s+(.*)$')
    for line in text.splitlines():
        match = first_hop.match(line)
        if match:
            last = dict(code=match.group(1).strip(), selected='>' in match.group(2), fib='*' in match.group(2),
                        destination=match.group(3))
            rest = match.group(4)
        elif last and re.match(r'^\s+[*> ]*\[\d+/\d+\] via ', line):
            last = dict(last, fib='*' in line)
            rest = line.strip(' *>')
        else:
            continue
        route = dict(last, next_hop=None, interface=None, distance=None, metric=None)
        cost = re.match(r'\[(\d+)/(\d+)\]', rest)
        if cost:
            route.update(distance=int(cost.group(1)), metric=int(cost.group(2)))
        via = re.search(r'via ([\d.]+)(?:, ([^\s,]+))?', rest)
        direct = re.search(r'directly connected, ([^\s,]+)', rest)
        if via:
            route.update(next_hop=via.group(1), interface=via.group(2))
        elif direct:
            route['interface'] = direct.group(1)
        routes.append(route)
    return routes


def parse_nat(text):
    entries = []
    for line in text.splitlines():
        words = line.split()
        if len(words) == 5 and words[2] in ('snat', 'dnat', 'masq'):
            entries.append(dict(pre_nat=words[0], post_nat=words[1], type=words[2], protocol=words[3],
                                timeout=number(words[4])))
    return entries


def parse_leases(text):
    names = ('address', 'mac', 'expires', 'pool', 'client')
    return [dict(zip(names, cells)) for cells in columns(text, 'IP address')]


def parse_lldp(text):
    names = ('device', 'interface', 'protocol', 'capabilities', 'platform', 'port')
    return [dict(zip(names, cells)) for cells in columns(text, 'Device ID')]


def parse_load_balance(text):
    """{group: {interface: status}}"""
    names = {'reachable': 'reachable', 'status': 'status', 'gateway': 'gateway', 'route table': 'route_table',
             'weight': 'weight', 'fo_priority': 'failover_priority'}
    groups, group, interface = {}, None, None
    for line in text.splitlines():
        match = re.match(r'^Group (\S+)', line)
        if match:
            group, interface = groups.setdefault(match.group(1), {}), None
            continue
        match = re.match(r'^\s+(\S.*?)\s*:\s*(.*?)\s*$', line)
        if not match or group is None:
            continue
        key, value = match.groups()
        if key == 'interface':
            interface = group[value] = {}
        elif interface is not None and key in names:
            interface[names[key]] = value == 'true' if key == 'reachable' else number(value)
    return groups


def parse_firewall(text):
    """{family: {rule set: {rule number or 'default': counters}}}"""
    found, rules = {}, None
    for line in text.splitlines():
        match = re.match(r'^(IPv4|IPv6) Firewall "([^"]+)"', line)
        if match:
            rules = found.setdefault(match.group(1).lower(), {}).setdefault(match.group(2), {})
            continue
        match = re.match(r'^(\d+)\s+(\d+)\s+(\d+)\s+(\S+)\s*(.*)$', line)
        if match and rules is not None:
            rule, packets, size, action, description = match.groups()
            description = description.strip()
            rules['default' if description == 'DEFAULT ACTION' else rule] = dict(
                packets=int(packets), bytes=int(size), action=action.lower(), description=description)
    return found


def parse_reboot(text):
    match = re.search(r'Reboot scheduled for \[(.*?)\]', text)
    return dict(scheduled=bool(match), at=match.group(1) if match else None)


PARSERS = {
    'arp': parse_arp,
    'dhcp leases': parse_leases,
    'firewall statistics': parse_firewall,
    'interfaces': parse_interfaces,
    'ip route': parse_routes,
    'lldp neighbors': parse_lldp,
    'load-balance status': parse_load_balance,
    'nat translations': parse_nat,
    'ntp': parse_ntp,
    'reboot': parse_reboot,
    'version': parse_version,
}
