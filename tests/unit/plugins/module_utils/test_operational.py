# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import absolute_import, division, print_function
__metaclass__ = type

import pytest

from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos import operational as op


@pytest.mark.parametrize('value', ['-f', 'a b', 'a;reboot', '$(x)', '', 'a\nb', 'a|b', "a'b"])
def test_host_refuses(value):
    with pytest.raises(ValueError):
        op.host(value)


@pytest.mark.parametrize('value', ['192.0.2.1', 'ns1.example.net', '2001:db8::1', '::1', 'bond0.4'])
def test_host_accepts(value):
    assert op.host(value) == value


@pytest.mark.parametrize('value', ['configuration commands', 'tech-support', 'journal', 'arp | sh', 'arp;x', 'arp\nx', ''])
def test_show_refuses(value):
    with pytest.raises(ValueError):
        op.show_command(value)


def test_ping():
    assert op.parse_ping('2 packets transmitted, 0 received, +2 errors, 100% packet loss, time 1077ms') == dict(
        sent=2, received=0, loss_percent=100.0)
    assert op.parse_ping('3 packets transmitted, 3 received, 0% packet loss, time 2003ms\n'
                         'rtt min/avg/max/mdev = 0.321/0.402/0.500/0.071 ms')['rtt'] == dict(min=0.321, avg=0.402, max=0.5)
    assert op.parse_ping('ping: unknown host x') is None


def test_traceroute():
    assert op.parse_traceroute('traceroute to 192.0.2.3 (192.0.2.3), 15 hops max, 38 byte packets\n'
                               ' 1  192.0.2.1  0.323 ms\n 2  *\n 3  192.0.2.3  1.5 ms !A\n') == [
        dict(hop=1, address='192.0.2.1', rtt=[0.323]), dict(hop=2, address=None, rtt=[]),
        dict(hop=3, address='192.0.2.3', rtt=[1.5])]


def test_interfaces():
    found = op.parse_interfaces(
        'Codes: S - State, L - Link, u - Up, D - Down, A - Admin Down\n'
        'Interface    IP Address                        S/L  Description                 \n'
        '---------    ----------                        ---  -----------                 \n'
        'bond0        -                                 u/u                              \n'
        'eth0         192.0.2.1/24                      u/D  the office                  \n'
        '             2001:db8::1/64                    \n')
    assert found == dict(
        bond0=dict(addresses=[], state='up', link='up', description=''),
        eth0=dict(addresses=['192.0.2.1/24', '2001:db8::1/64'], state='up', link='down', description='the office'))


def test_routes():
    found = op.parse_routes(
        'S    *> 0.0.0.0/0 [200/0] via 192.0.2.254, bond0.4\n'
        'S       0.0.0.0/0 [210/0] via 198.51.100.1, eth3\n'
        'C    *> 192.0.2.0/24 is directly connected, bond0.4\n')
    assert [(r['destination'], r['fib'], r['distance'], r['next_hop'], r['interface']) for r in found] == [
        ('0.0.0.0/0', True, 200, '192.0.2.254', 'bond0.4'), ('0.0.0.0/0', False, 210, '198.51.100.1', 'eth3'),
        ('192.0.2.0/24', True, None, None, 'bond0.4')]


def test_load_balance():
    found = op.parse_load_balance(
        'Group WAN\n    Balance Local  : true\n\n  interface   : eth3\n  reachable   : true\n  status      : active\n'
        '  gateway     : 192.0.2.1\n  route table : 202\n  weight      : 100%\n  fo_priority : 100\n  flows\n'
        '      WAN Out   : 736K\n')
    assert found == dict(WAN=dict(eth3=dict(reachable=True, status='active', gateway='192.0.2.1', route_table=202,
                                            weight='100%', failover_priority=100)))


def test_firewall():
    found = op.parse_firewall(
        'IPv4 Firewall "WAN_IN"  [WAN to internal]\n\n Active on (eth3,IN) \n\n'
        'rule  packets     bytes       action  description\n----  -------     -----       ------  -----------\n'
        '10    258193      73922561    ACCEPT  Return traffic\n10000 5           60          DROP    DEFAULT ACTION\n')
    assert found['ipv4']['WAN_IN']['10']['packets'] == 258193
    assert found['ipv4']['WAN_IN']['default'] == dict(packets=5, bytes=60, action='drop', description='DEFAULT ACTION')


def test_tables():
    header = 'IP address      Hardware Address   Lease expiration     Pool       Client Name\n'
    dashes = '----------      ----------------   ----------------     ----       -----------\n'
    assert op.parse_leases(header + dashes) == []
    row = '192.0.2.9       02:00:00:00:00:01  2026/01/01 10:00:00  LAN        nas\n'
    assert op.parse_leases(header + dashes + row) == [
        dict(address='192.0.2.9', mac='02:00:00:00:00:01', expires='2026/01/01 10:00:00', pool='LAN', client='nas')]
    assert op.parse_arp('Address HWtype HWaddress Flags Mask Iface\n192.0.2.9 (incomplete) bond0.4\n'
                        '192.0.2.8 ether 02:00:00:00:00:02 C eth0\n') == [
        dict(address='192.0.2.9', interface='bond0.4', complete=False, mac=None),
        dict(address='192.0.2.8', interface='eth0', complete=True, mac='02:00:00:00:00:02')]


def test_reboot():
    assert op.parse_reboot('No reboot currently scheduled') == dict(scheduled=False, at=None)
    assert op.parse_reboot('Reboot scheduled for [Sat Dec 26 03:30:00 2026]')['at'] == 'Sat Dec 26 03:30:00 2026'


def test_ntp_without_the_leading_spaces_of_the_first_line():
    found = op.parse_ntp('remote           refid      st t when poll reach   delay   offset  jitter\n'
                         '==============================================================================\n'
                         '*192.0.2.3       .PPS.            1 u  273 1024  377   24.386   -0.002   0.016\n'
                         ' 192.0.2.4       .INIT.          16 u    - 1024    0    0.000    0.000   0.000\n')
    assert [(p['remote'], p['stratum'], p['status'], p['offset']) for p in found] == [
        ('192.0.2.3', 1, 'selected', -0.002), ('192.0.2.4', 16, None, 0.0)]
