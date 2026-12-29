# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Every declarative module: which options it has, and which node each option is.

The modules in plugins/modules are written from this file by tools/generate-modules. Allowed values and defaults are
those of the command templates of EdgeOS v3.
"""
from __future__ import absolute_import, division, print_function
__metaclass__ = type

from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.fields import (
    Bindings, Bool, Dict, Enabled, Flag, Int, List, NoFlag, NotTrue, Secret, Str, Table, TrueFalse, YesNo, since)
from ansible_collections.lemchenet.edgeos.plugins.module_utils.network.edgeos.obj import Object


def description(what):
    return Str('Description of the %s.' % what)


def enabled(what):
    return NoFlag('Whether the %s is in use.' % what, 'disable')


def name(what, **spec):
    return dict(name=Str('Name of the %s.' % what, **spec))


# ---------------------------------------------------------------------------------------------------------------------
# Firewall
# ---------------------------------------------------------------------------------------------------------------------

def group(kind, title, member, help, example):
    return Object('firewall group %s-group {name}' % kind, title, name('group'),
                  description=description('group'), example=dict(name='EXAMPLE', description='Example', **{member: example}),
                  **{member: List(help)})


def endpoint(side, prefix='', mac=False):
    fields = dict(
        address=Str('Address, network or range. V(!) in front matches everything else.'),
        port=Str('Port name, number or range, or several separated by commas. V(!) in front matches everything else.'),
        port_group=Str('Port group.', 'group port-group'))
    for kind in ('address', 'network'):
        fields['%s%s_group' % (prefix.replace('-', '_'), kind)] = Str(
            '%s group.' % kind.capitalize(), 'group %s%s-group' % (prefix, kind))
    if mac:
        fields['mac_address'] = Str('MAC address.')
    return Dict('The %s to match. The options combine, and one you leave out is not matched on.' % side,
                match=True, **fields)


def rule_fields(family):
    prefix = 'ipv6-' if family == 'ipv6' else ''
    actions = dict(ipv4=['accept', 'drop', 'reject', 'reject-tcp'], ipv6=['accept', 'drop', 'reject'],
                   modify=['accept', 'drop', 'modify'])[family]
    fields = dict(
        description=description('rule'),
        enabled=enabled('rule'),
        action=Str('What to do with a matching packet.', choices=actions),
        protocol=Str('Protocol name or number, V(tcp_udp) or V(all). V(!) in front matches everything else.'),
        logging=Bool('Log matching packets.', 'log'),
        state=Enabled('Connection states to match.', choices=['established', 'invalid', 'new', 'related']),
        ipsec=Str('Match packets that came through IPsec, or that did not.', choice=True,
                  choices=['match-ipsec', 'match-none']),
        dscp=Int('DiffServ code point to match, 0 to 63.'),
        mark=Str('Packet mark to match, 0 to 255 or C(value/mask) in hexadecimal. V(!) in front negates.'),
        tcp_flags=Str('TCP flags to match, such as V(SYN,!ACK,!FIN,!RST).', 'tcp flags'),
        recent_count=Int('Match a source seen more than this many times, 1 to 255.', 'recent count'),
        recent_time=Int('Match a source seen in this many seconds.', 'recent time'),
        limit=Dict('Match up to a rate.', match=True,
                   rate=Str('Average rate, such as V(10/second).'),
                   burst=Int('Packets allowed above the rate.')),
        source=endpoint('source', prefix, mac=True),
        destination=endpoint('destination', prefix),
        time=Dict('When the rule applies.', match=True,
                  startdate=Str('First date.'), stopdate=Str('Last date.'),
                  starttime=Str('Start time of day.'), stoptime=Str('End time of day.'),
                  weekdays=Str('Days of the week.'), monthdays=Str('Days of the month.'),
                  utc=Flag('The times are UTC.'),
                  contiguous=Flag('A stop time before the start time is one period over midnight.')),
        p2p=List('Peer-to-peer applications to match.',
                 choices=['all', 'applejuice', 'bittorrent', 'directconnect', 'edonkey', 'gnutella', 'kazaa']))
    if family == 'ipv6':
        fields['icmpv6_type'] = Str('ICMPv6 type name, or type/code.', 'icmpv6 type')
        return fields
    fields['icmp'] = Dict('ICMP type to match, by name or by number.', match=True,
                          type_name=Str('Type name, such as V(echo-request).'),
                          type=Int('Type number.'), code=Int('Code number.'))
    fields['fragment'] = Str('Match fragments, or packets that are not one.', choice=True,
                             choices=['match-frag', 'match-non-frag'])
    fields['application'] = Dict('Application to match (deep packet inspection).', match=True,
                                 category=Str('Category of applications.'),
                                 custom_category=Str('Your own category (M(lemchenet.edgeos.edgeos_traffic_analysis)).'))
    if family == 'modify':
        fields['connmark'] = Str('Connection mark to match. V(!) in front negates.')
        fields['probability'] = Str('Match this percentage of the packets.', 'statistic probability')
        fields['modify'] = Dict(
            'What to change, with O(rules[].action=modify).',
            table=Str('Routing table for the packet, V(main) or 1 to 200.'),
            lb_group=Str('Load-balance group for the packet.'),
            mark=Str('Packet mark to set.'),
            dscp=Int('DiffServ code point to set.'),
            tcp_mss=Str('TCP MSS to set.'),
            connmark=Dict('Connection mark.',
                          set_mark=Int('Mark to set.'),
                          save_mark=Flag('Copy the packet mark to the connection mark.'),
                          restore_mark=Flag('Copy the connection mark to the packet mark.')))
    return fields


def ruleset(node, title, family, example):
    fields = dict(
        description=description('rule set'),
        enable_default_log=Flag('Log packets that no rule matched.'),
        rules=Table('The rules. A complete list: a rule you leave out is removed, and each rule is exactly what you '
                    'wrote.', 'rule', 'number', 'Rule number, 1 to 9999. The lowest number matches first.', 'int',
                    **rule_fields(family)))
    if family != 'modify':
        fields['default_action'] = Str('What to do with a packet that no rule matched. EdgeOS defaults to V(drop).',
                                       choices=['accept', 'drop', 'reject'])
    return Object('firewall %s {name}' % node, title, name('rule set'), example=example,
                  bindings=Bindings(node, ['in', 'out'] if family == 'modify' else ['in', 'out', 'local']), **fields)


# ---------------------------------------------------------------------------------------------------------------------
# Interfaces
# ---------------------------------------------------------------------------------------------------------------------

BINDINGS = 'Rule sets are bound with O(ignore:interfaces) in M(lemchenet.edgeos.edgeos_firewall_ruleset).'


def interface(what, address=None):
    return dict(
        description=description(what),
        enabled=enabled(what),
        address=List(address or 'Addresses with prefix length, V(dhcp) or V(dhcpv6). Removing the address you connect '
                     'to cuts you off.'),
        mtu=Int('MTU, 68 to 9000.'))


def ip_options():
    return Dict('IPv4 settings.',
                enable_proxy_arp=Flag('Answer ARP for other hosts.'),
                proxy_arp_pvlan=Flag('Private VLAN proxy ARP.'),
                source_validation=Str('Reverse path check.', choices=['strict', 'loose', 'disable']))


# ---------------------------------------------------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------------------------------------------------

def static_route(kind, title, example):
    onlink = kind.startswith('interface-')
    fields = dict(
        description=description('next hop'),
        distance=Int('Distance, 1 to 255. The lowest wins.'),
        enabled=enabled('next hop'))
    if onlink:
        hops = Table('The interfaces to send the packets to. A complete list.', 'next-hop-interface',
                     'next_hop_interface', 'Interface.', **fields)
    else:
        fields['bfd'] = Flag('Watch the next hop with BFD.')
        hops = Table('The routers to send the packets to. A complete list.', 'next-hop', 'next_hop',
                     'Address of the router.', **fields)
    more = {} if onlink else dict(blackhole=Dict(
        'Drop the packets silently. V({}) is enough to turn this on.', presence=True,
        description=description('blackhole route'),
        distance=Int('Distance, 1 to 255.'),
        enabled=enabled('blackhole route')))
    return Object('protocols static %s {destination}' % kind, title,
                  dict(destination=Str('Network to reach, with prefix length.')), next_hops=hops, example=example, **more)


def access_list_endpoint(side):
    return Dict('The %s to match, one of O(ignore:any), O(ignore:host), or O(ignore:network) with '
                'O(ignore:inverse_mask).' % side, match=True,
                any=Flag('Any address.'), host=Str('One address.'), network=Str('Network address.'),
                inverse_mask=Str('Inverse mask of the network.'))


# ---------------------------------------------------------------------------------------------------------------------
# System
# ---------------------------------------------------------------------------------------------------------------------

LEVELS = ['emerg', 'alert', 'crit', 'err', 'warning', 'notice', 'info', 'debug']


def facilities():
    return Table('What to log. A complete list.', 'facility', 'facility', 'Syslog facility, or V(all).',
                 level=Str('Lowest level to log. EdgeOS defaults to V(err).', choices=LEVELS))


def offload(what, *names):
    fields = dict((name.lower(), Bool('Offload %s.' % name)) for name in names)
    fields['table_size'] = Int('Size of the flow table, a power of 2.')
    return Dict('Hardware offload for %s.' % what, **fields)


def radius(help):
    return Table(help, 'radius-server', 'server', 'Address of the server.',
                 key=Secret('Key for the server.'), port=Int('Port.'))


def snmp_key(what, *types):
    return Dict('%s.' % what,
                type=Str('Protocol.', choices=list(types)),
                plaintext_key=Secret('Key, at least 8 characters. EdgeOS stores that of a user encrypted, so a task with '
                                     'this option changes something in every run. Leave it out once it is set, and the '
                                     'key stays.', replaces='encrypted-key'),
                encrypted_key=Secret('Encrypted key. That of a user only fits its engine ID.', replaces='plaintext-key'))


def snmp_v3():
    return Dict(
        'SNMP v3.',
        engineid=Str('Engine ID, hexadecimal.'),
        views=Table('Views. A complete list.', 'view', 'name', 'Name of the view.',
                    oids=Table('Parts of the tree. A complete list.', 'oid', 'oid', 'OID.',
                               exclude=Flag('Leave this part out of the view.'),
                               mask=Str('Bit mask of the parts of the OID that count.'))),
        groups=Table('Groups. A complete list.', 'group', 'name', 'Name of the group.',
                     mode=Str('Access. EdgeOS defaults to V(ro).', choices=['ro', 'rw']),
                     seclevel=Str('Whether messages must be encrypted (V(priv)) or only signed (V(auth)).',
                                  choices=['auth', 'priv']),
                     view=Str('View the group may see.')),
        users=Table('Users. A complete list.', 'user', 'name', 'Name of the user.',
                    auth=snmp_key('How messages are signed', 'md5', 'sha'),
                    privacy=snmp_key('How messages are encrypted', 'des', 'aes'),
                    engineid=Str('Engine ID the keys were made for. EdgeOS sets it, and it stays when you leave it out.',
                                 keep=True),
                    group=Str('Group.'), mode=Str('Access. EdgeOS needs it.', choices=['ro', 'rw']),
                    tsm_key=Str('Fingerprint or file name of the TSM certificate.', no_log=False)),
        trap_targets=Table('Where to send notifications. A complete list.', 'trap-target', 'address', 'Address.',
                           auth=snmp_key('How messages are signed', 'md5', 'sha'),
                           privacy=snmp_key('How messages are encrypted', 'des', 'aes'),
                           engineid=Str('Engine ID, needed for V(trap).'),
                           port=Int('Port. EdgeOS defaults to V(162).'),
                           protocol=Str('Protocol. EdgeOS defaults to V(udp).', choices=['tcp', 'udp']),
                           type=Str('Type of notification. EdgeOS defaults to V(inform).', choices=['inform', 'trap']),
                           user=Str('User name.')),
        tsm=Dict('Transport security.',
                 local_key=Str('Fingerprint or file name of the server certificate.', no_log=False),
                 port=Int('Port. EdgeOS defaults to V(10161).')))


ENCRYPTION = ['aes128', 'aes256', 'aes128gcm128', 'aes256gcm128', '3des']
HASHES = ['md5', 'sha1', 'sha256', 'sha384', 'sha512']
DH_GROUPS = [2, 5] + list(range(14, 27))


def proposals(encryption, **more):
    return Table('Proposals. A complete list, and EdgeOS needs at least one.', 'proposal', 'number',
                 'Proposal number, 1 to 65535.', 'int',
                 encryption=Str('Encryption. EdgeOS defaults to V(aes128).', choices=encryption),
                 hash=Str('Hash. EdgeOS defaults to V(sha1).', choices=HASHES), **more)


def tunnel_end(side):
    return Dict('The %s side of the traffic to encrypt.' % side, match=True,
                prefix=Str('Network.'), port=Str('TCP or UDP port.'))


def queue(kind, **fields):
    return Table('%s queues. A complete list.' % kind.capitalize(), kind + ' queue', 'number',
                 'Queue number, 1 to 32767, unique among all queues.', 'int',
                 description=description('queue'),
                 bandwidth=Str('Bandwidth, such as V(100mbit). EdgeOS needs it.'), **fields)


def child_queue(kind, **fields):
    return queue(kind, parent=Str('Number of the parent queue. EdgeOS needs it.'),
                 priority=Int('Priority for bandwidth that is left over, 0 to 7.'), **fields)


def burst():
    return Dict('Burst.', burst_rate=Str('Rate.'), burst_size=Str('Size.'))


def queue_types(kind, title, **fields):
    return Table('%s. A complete list.' % title, 'queue-type ' + kind, 'name', 'Name of the queue type.', **fields)


def queue_match(side):
    return Dict('The %s to match.' % side, match=True, address=Str('Network.'), port=Str('Port.'))


def source_validation():
    return Dict('IPv4 settings.',
                source_validation=Str('Reverse path check.', choices=['strict', 'loose', 'disable']))


ADDRESSES = 'IPv4 or IPv6 addresses to listen on. Without any, the service listens on all.'

OBJECTS = dict(
    # Firewall
    firewall_group_address=group('address', 'an IPv4 address group', 'address',
                                 'Addresses, networks and ranges (C(192.0.2.1-192.0.2.200)). A complete list.',
                                 ['192.0.2.10', '192.0.2.128/25']),
    firewall_group_network=group('network', 'an IPv4 network group', 'network', 'Networks. A complete list.',
                                 ['192.0.2.0/24']),
    firewall_group_port=group('port', 'a port group', 'port',
                              'Port names, numbers and ranges (C(1001-1050)). A complete list.', ['http', '8443']),
    firewall_group_ipv6_address=group('ipv6-address', 'an IPv6 address group', 'ipv6_address',
                                      'Addresses and networks. A complete list.', ['2001:db8::10']),
    firewall_group_ipv6_network=group('ipv6-network', 'an IPv6 network group', 'ipv6_network',
                                      'Networks. A complete list.', ['2001:db8::/64']),
    firewall_ruleset=ruleset(
        'name', 'an IPv4 firewall rule set', 'ipv4',
        dict(name='WAN_LOCAL', default_action='drop', description='Internet to the router', enable_default_log=True,
             interfaces=[dict(interface='eth0', direction='local')],
             rules=[dict(number=10, description='Return traffic', action='accept', state=['established', 'related']),
                    dict(number=20, description='SSH from the office', action='accept', protocol='tcp',
                         source=dict(address_group='OFFICE'), destination=dict(port='22'))])),
    firewall_ipv6_ruleset=ruleset(
        'ipv6-name', 'an IPv6 firewall rule set', 'ipv6',
        dict(name='WANv6_LOCAL', default_action='drop', interfaces=[dict(interface='eth0', direction='local')],
             rules=[dict(number=10, action='accept', state=['established', 'related']),
                    dict(number=20, action='accept', protocol='ipv6-icmp')])),
    firewall_modify=ruleset(
        'modify', 'an IPv4 modify rule set (policy routing)', 'modify',
        dict(name='balance', interfaces=[dict(interface='bond0.4', direction='in')],
             rules=[dict(number=10, action='modify', destination=dict(network_group='NETWORK_LAN'),
                         modify=dict(table='main')),
                    dict(number=9999, action='modify', modify=dict(lb_group='WAN_FAILOVER'))])),
    firewall=Object(
        'firewall', 'the global firewall settings', removable=False,
        example=dict(all_ping=True, source_validation='strict',
                     options=dict(mss_clamp=dict(interface_type=['pppoe'], mss=1412))),
        all_ping=Bool('Answer IPv4 pings. EdgeOS defaults to V(true).'),
        broadcast_ping=Bool('Answer IPv4 broadcast pings. EdgeOS defaults to V(false).'),
        ip_src_route=Bool('Accept IPv4 packets with a source route. EdgeOS defaults to V(false).'),
        ipv6_src_route=Bool('Accept IPv6 packets with a routing header. EdgeOS defaults to V(false).'),
        receive_redirects=Bool('Accept IPv4 ICMP redirects. EdgeOS defaults to V(false).'),
        ipv6_receive_redirects=Bool('Accept ICMPv6 redirects. EdgeOS defaults to V(false).'),
        send_redirects=Bool('Send IPv4 ICMP redirects. EdgeOS defaults to V(true).'),
        log_martians=Bool('Log IPv4 packets with impossible addresses. EdgeOS defaults to V(true).'),
        syn_cookies=Bool('Use TCP SYN cookies. EdgeOS defaults to V(true).'),
        source_validation=Str('Reverse path check (RFC 3704). EdgeOS defaults to V(disable).',
                              choices=['strict', 'loose', 'disable']),
        options=Dict('Firewall options.',
                     mss_clamp=Dict('Limit the TCP MSS of IPv4.',
                                    interface_type=List('Types of interface.', choices=[
                                        'all', 'l2tpc', 'pppoe', 'pptp', 'tun', 'vti', 'wg']),
                                    mss=Int('MSS. EdgeOS defaults to V(1412).')),
                     mss_clamp6=Dict('Limit the TCP MSS of IPv6.',
                                     interface_type=List('Types of interface.', choices=[
                                         'all', 'pppoe', 'pptp', 'tun', 'v6tun', 'wg']),
                                     mss=Int('MSS. EdgeOS defaults to V(1412).')))),

    # Interfaces
    interface_ethernet=Object(
        'interfaces ethernet {name}', 'an Ethernet interface', name('interface'), note=BINDINGS,
        example=dict(name='eth0', description='management', address=['192.0.2.1/24']),
        bond_group=Str('Bonding interface this one belongs to.'),
        duplex=Str('Duplex. EdgeOS defaults to V(auto).', choices=['auto', 'half', 'full']),
        speed=Str('Speed in Mbit/s. EdgeOS defaults to V(auto).', choices=['auto', '10', '100', '1000', '10000']),
        mac=Str('MAC address to use.'), ip=ip_options(), **interface('interface')),
    interface_bonding=Object(
        'interfaces bonding {name}', 'a bonding interface', name('interface'), note=BINDINGS,
        example=dict(name='bond0', mode='802.3ad', hash_policy='layer2+3', mtu=9000),
        mode=Str('Bonding mode. EdgeOS defaults to V(802.3ad).',
                 choices=['802.3ad', 'active-backup', 'broadcast', 'round-robin', 'transmit-load-balance',
                          'adaptive-load-balance', 'xor-hash']),
        hash_policy=Str('How to spread packets. EdgeOS defaults to V(layer2).',
                        choices=['layer2', 'layer2+3', 'layer3+4']),
        primary=Str('Primary interface.'), mac=Str('MAC address to use.'), ip=ip_options(),
        **interface('interface')),
    interface_vif=Object(
        '@interface vif {vif}', 'a VLAN on an interface',
        dict(interface=Str('Interface that carries the VLAN, such as V(bond0).'), vif=Int('VLAN ID, 0 to 4094.')),
        note=BINDINGS, example=dict(interface='bond0', vif=4, description='lan', address=['192.0.2.1/24']),
        ip=ip_options(), **interface('VLAN')),
    interface_vti=Object(
        'interfaces vti {name}', 'a VPN tunnel interface', name('interface'), note=BINDINGS, added='2.1.0',
        example=dict(name='vti0', description='Office', address=['198.51.100.1/30'], mtu=1436),
        ip=source_validation(), **interface('interface', 'Addresses with prefix length. A complete list.')),
    interface_pppoe=Object(
        '@interface pppoe {unit}', 'a PPPoE connection',
        dict(interface=Str('Interface that carries it, V(eth0), V(eth0.10) or V(switch0). Not a bond.'),
             unit=Int('Unit, 0 to 15. Unit 0 is the interface V(pppoe0).')),
        note='Bind rule sets to V(pppoe0) with M(lemchenet.edgeos.edgeos_firewall_ruleset), once the connection is on the '
             'device. Bandwidth, traffic policy, OSPF, RIP and router advertisements have no options here.',
        added='2.1.0',
        example=dict(interface='eth0', unit=0, user_id='alice@example.net', password='{{ vault_pppoe_password }}',
                     mtu=1492, default_route='auto', name_server='none'),
        description=description('connection'), user_id=Str('User name.'), password=Secret('Password.'),
        mtu=Int('MTU, 68 to 1500. EdgeOS defaults to V(1492).'),
        default_route=Str('Default route through the connection. EdgeOS defaults to V(auto).',
                          choices=['auto', 'force', 'none']),
        name_server=Str('Use the name servers of the provider. EdgeOS defaults to V(auto).', choices=['auto', 'none']),
        local_address=Str('Own address.'), remote_address=Str('Address of the other end.'),
        access_concentrator=Str('Only connect to this concentrator.'), service_name=Str('Only connect to this service.'),
        host_uniq=Str('Identifier of the router for the provider, in hexadecimal.'),
        connect_on_demand=Flag('Only connect when there is traffic.'),
        idle_timeout=Int('Seconds without traffic before the connection ends.'), multilink=Flag('PPP multilink.'),
        redirect=Str('Interface to send incoming packets to.'), ip=source_validation(),
        ipv6=Dict('IPv6 settings.',
                  enable=Dict('Ask for IPv6. V({}) is enough to turn this on.', presence=True,
                              local_identifier=Str('Own identifier.'), remote_identifier=Str('That of the other end.')),
                  address=Dict('Addresses.', autoconf=Flag('Stateless configuration.'),
                               eui64=List('Networks to make an address in from the MAC address. A complete list.'),
                               secondary=List('More addresses. A complete list.')),
                  disable_forwarding=Flag('No forwarding on this interface.'),
                  dup_addr_detect_transmits=Int('Messages to find duplicate addresses. EdgeOS defaults to V(1).')),
        dhcpv6_pd=Dict(
            'IPv6 prefix delegation.', duid=Str('DUID.'), no_dns=Flag('Do not use the DNS servers of the provider.'),
            prefix_only=Flag('Do not ask for an address of the connection itself.'),
            rapid_commit=Bool('Rapid commit. EdgeOS defaults to V(true).'),
            pd=Table('Prefixes to ask for. A complete list.', 'pd', 'number', 'Number.', 'int',
                     prefix_length=Str('Length of the prefix, such as V(/56). EdgeOS defaults to V(/64).'),
                     interfaces=Table('Interfaces that get a part of it. A complete list.', 'interface', 'interface',
                                      'Interface.', host_address=Str('Host part of the address, such as V(::1).'),
                                      no_dns=Flag('Do not announce DNS servers.'), prefix_id=Str('Number of the part.'),
                                      service=Str('How clients get an address.', choices=[
                                          'slaac', 'dhcpv6-stateless', 'dhcpv6-stateful']),
                                      static_mappings=Table('Fixed addresses. A complete list.', 'static-mapping',
                                                            'name', 'Name.', host_address=Str('Host part.'),
                                                            identifier=Str('Client identifier.')))))),
    interface_loopback=Object(
        'interfaces loopback {name}', 'the loopback interface', name('interface, V(lo)'),
        example=dict(name='lo', address=['192.0.2.1/32']),
        description=description('interface'), address=List('Addresses with prefix length. A complete list.')),

    # Routing
    static_route=static_route('route', 'an IPv4 static route', dict(
        destination='198.51.100.0/24', next_hops=[dict(next_hop='192.0.2.254', distance=100)])),
    static_route6=static_route('route6', 'an IPv6 static route', dict(
        destination='2001:db8:1::/48', next_hops=[dict(next_hop='2001:db8::1')])),
    static_interface_route=static_route('interface-route', 'an IPv4 static route to an interface', dict(
        destination='198.51.100.0/24', next_hops=[dict(next_hop_interface='tun0')])),
    static_interface_route6=static_route('interface-route6', 'an IPv6 static route to an interface', dict(
        destination='2001:db8:1::/48', next_hops=[dict(next_hop_interface='tun0')])),
    static_bfd=Object(
        'protocols static bfd', 'BFD for static routes', example=dict(all_interfaces=True),
        all_interfaces=Flag('Use BFD on all interfaces.'),
        interface=List('Interfaces to use BFD on. A complete list.')),
    load_balance_group=Object(
        'load-balance group {name}', 'a load-balance group', name('group'),
        example=dict(name='WAN_FAILOVER', lb_local=True, interfaces=[
            dict(interface='eth0', route_test=dict(type=dict(ping=dict(target='192.0.2.1')))),
            dict(interface='eth1', failover_only=True)]),
        exclude_local_dns=Bool('Leave out the DNS packets of the router itself. EdgeOS defaults to V(false).'),
        flush_on_active=Bool('Flush all connections when an interface comes back. EdgeOS defaults to V(true).'),
        gateway_update_interval=Int('Seconds between checks of the route. EdgeOS defaults to V(20).'),
        lb_local=Bool('Balance the traffic of the router itself. EdgeOS defaults to V(true).'),
        lb_local_metric_change=Bool('Change the metric of the route. Deprecated in EdgeOS.'),
        reachability_script=Str('Script in C(/config/scripts) to run when reachability changes.'),
        transition_script=Str('Script in C(/config/scripts) to run when an interface goes up or down.'),
        sticky=Enabled('What keeps a connection on the same interface.',
                       choices=['dest-addr', 'dest-port', 'proto', 'source-addr', 'source-port']),
        interfaces=Table(
            'The interfaces in the group. A complete list.', 'interface', 'interface', 'Interface.',
            failover_only=Flag('Only use this interface when the others fail.'),
            failover_priority=Int('Priority for failover, 0 to 100. EdgeOS defaults to V(60).'),
            weight=Int('Weight. EdgeOS defaults to V(50).'),
            route=Dict('Route for this interface.', default=Flag('Use the default gateway.'),
                       table=Int('Policy routing table, 1 to 200.')),
            route_test=Dict(
                'How to test the interface.',
                initial_delay=Int('Seconds before the first test.'),
                interval=Int('Seconds between tests. EdgeOS defaults to V(10).'),
                count=Dict('Tests before the state changes.',
                           failure=Int('Failures before the interface is down. EdgeOS defaults to V(3).'),
                           success=Int('Successes before the interface is up. EdgeOS defaults to V(3).')),
                type=Dict('The test. Use one of the options.', match=True,
                          default=Flag('Ping the default target of EdgeOS.'),
                          ping=Dict('Ping a host.', target=Str('Address to ping.')),
                          script=Str('Path of a script to run.'))))),
    policy_access_list=Object(
        'policy access-list {number}', 'an IPv4 access list',
        dict(number=Int('List number. 1-99 and 1300-1999 are standard lists, 100-199 and 2000-2699 extended ones.')),
        example=dict(number=100, description='MANAGEMENT', rules=[
            dict(number=10, action='permit', source=dict(host='192.0.2.10'), destination=dict(any=True))]),
        description=description('list'),
        rules=Table('The rules. A complete list.', 'rule', 'number', 'Rule number, 1 to 65535.', 'int',
                    action=Str('What to do with a match.', choices=['permit', 'deny']),
                    description=description('rule'),
                    source=access_list_endpoint('source'), destination=access_list_endpoint('destination'))),
    policy_prefix_list=Object(
        'policy prefix-list {name}', 'an IPv4 prefix list', name('list'), added='3.1.0',
        example=dict(name='FROM_CLUSTER', rules=[dict(number=10, action='permit', prefix='198.51.100.10/32')]),
        note='A prefix that matches no rule is denied.',
        description=description('list'),
        rules=Table('The rules. A complete list.', 'rule', 'number', 'Rule number, 1 to 65535.', 'int',
                    action=Str('What to do with a match.', choices=['permit', 'deny']),
                    description=description('rule'), prefix=Str('Network to match.'),
                    ge=Int('Match prefixes in the network that are at least this long, 0 to 32.'),
                    le=Int('Match prefixes in the network that are at most this long, 0 to 32.'))),
    bgp=Object(
        'protocols bgp {asn}', 'the BGP router', dict(asn=Int('AS number of the router, 1 to 4294967294.')),
        added='3.1.0',
        example=dict(asn=64512, parameters=dict(router_id='192.0.2.1', log_neighbor_changes=True), neighbors=[
            dict(address='192.0.2.31', remote_as=64513, passive=True, maximum_prefix=10,
                 soft_reconfiguration_inbound=True, timers=dict(keepalive=3, holdtime=9),
                 prefix_list=dict(**{'import': 'FROM_CLUSTER', 'export': 'NOTHING'}))]),
        note='EdgeOS runs one BGP router. Peer groups, address families and redistribution have no options here.',
        network=List('Networks to announce. A complete list.'),
        maximum_paths=Dict('How many equal routes to use at once. EdgeOS defaults to one.',
                           ebgp=Int('Routes from other AS numbers, 2 to 64.'),
                           ibgp=Int('Routes from the own AS number, 2 to 64.')),
        parameters=Dict('General settings.', router_id=Str('Router ID, an IPv4 address.'),
                        log_neighbor_changes=Flag('Log when a session comes up or goes down, and why.')),
        neighbors=Table(
            'The neighbors. A complete list.', 'neighbor', 'address', 'Address of the neighbor.',
            description=description('neighbor'), remote_as=Int('AS number of the neighbor. EdgeOS requires it.'),
            password=Secret('Password for the TCP MD5 signature of the session.'),
            passive=Flag('Wait for the neighbor to open the session.'),
            shutdown=Flag('Keep the neighbor configured, without a session.'),
            ebgp_multihop=Int('Hops allowed to a neighbor in another AS that is not directly connected, 1 to 255.'),
            update_source=Str('Address or interface to open the session from.'),
            maximum_prefix=Int('Close the session when the neighbor announces more networks than this.'),
            soft_reconfiguration_inbound=Flag('Keep what the neighbor announced, so a filter can change without a new '
                                              'session.', 'soft-reconfiguration inbound'),
            bfd=Flag('Close the session when BFD loses the neighbor.', 'fall-over bfd'),
            timers=Dict('Timers of the session.',
                        keepalive=Int('Seconds between keepalives. EdgeOS defaults to V(60).'),
                        holdtime=Int('Seconds without a keepalive until the session closes, 0 for never or 3 to 65535. '
                                     'EdgeOS defaults to V(180).')),
            prefix_list=Dict('Prefix lists, declared with M(lemchenet.edgeos.edgeos_policy_prefix_list).',
                             **{'import': Str('Filter for what the neighbor announces.'),
                                'export': Str('Filter for what is announced to the neighbor.')}))),

    # NAT
    nat_rule=Object(
        'service nat rule {number}', 'a NAT rule',
        dict(number=Int('Rule number. 1 to 4999 are destination rules, 5000 to 9999 source and masquerade rules.')),
        example=dict(number=5010, description='Masquerade for WAN', type='masquerade', outbound_interface='eth0'),
        description=description('rule'), enabled=enabled('rule'),
        type=Str('Type of NAT.', choices=['source', 'destination', 'masquerade']),
        protocol=Str('Protocol name or number, V(tcp_udp) or V(all). V(!) in front matches everything else.'),
        logging=Bool('Log matching packets.', 'log'), exclude=Flag('Do not translate matching packets.'),
        inbound_interface=Str('Interface the packet came in on, for destination NAT.'),
        outbound_interface=Str('Interface the packet leaves on, for source NAT and masquerade.'),
        source=endpoint('source'), destination=endpoint('destination'),
        inside_address=Dict('New destination, for destination NAT.', match=True,
                            address=Str('Address, network or range.'), port=Str('Port or range.')),
        outside_address=Dict('New source, for source NAT.', match=True,
                             address=Str('Address, network or range.'), port=Str('Port or range.'))),
    port_forward=Object(
        'port-forward', 'the port forwards',
        example=dict(wan_interface='eth0', lan_interface=['bond0.4'], hairpin_nat=True, auto_firewall=True, rules=[
            dict(number=1, description='Web', protocol='tcp', original_port='443',
                 forward_to=dict(address='192.0.2.10', port='443'))]),
        auto_firewall=Bool('Open the firewall for the forwards. EdgeOS defaults to V(true).'),
        hairpin_nat=Bool('Make the forwards work from the LAN too. EdgeOS defaults to V(true).'),
        wan_interface=Str('WAN interface.'), lan_interface=List('LAN interfaces. A complete list.'),
        rules=Table('The forwards. A complete list: one you leave out is closed.', 'rule', 'number', 'Rule number.',
                    'int', description=description('forward'),
                    protocol=Str('Protocol. EdgeOS defaults to V(tcp_udp).', choices=['tcp', 'udp', 'tcp_udp']),
                    original_port=Str('Port or range on the WAN side.'),
                    forward_to=Dict('Where to send it.', address=Str('Address on the LAN.'),
                                    port=Str('Port or range.')))),

    # Services
    dhcp_relay=Object(
        'service dhcp-relay', 'the DHCP relay', example=dict(interface=['eth0', 'bond0.4'], server=['192.0.2.3']),
        interface=List('Interfaces to relay on, those of the clients and of the servers. A complete list.'),
        server=List('DHCP servers. A complete list.'),
        relay_options=Dict('Relay options.',
                           hop_count=Int('Drop packets with this many hops. EdgeOS defaults to V(10).'),
                           max_size=Int('Largest packet, 64 to 1400. EdgeOS defaults to V(576).'),
                           port=Int('Port to listen on.'),
                           relay_agents_packets=Str('What to do with packets that have relay options already. EdgeOS '
                                                    'defaults to V(forward).',
                                                    choices=['append', 'replace', 'forward', 'discard']))),
    dhcp_server=Object(
        'service dhcp-server', 'the DHCP server as a whole', removable=False,
        note='The networks are declared with M(lemchenet.edgeos.edgeos_dhcp_server_network).',
        example=dict(enabled=True, use_dnsmasq=True),
        enabled=NotTrue('Whether the server runs. EdgeOS defaults to V(true).', 'disabled'),
        hostfile_update=Bool('Write the leases to C(/etc/hosts). EdgeOS defaults to V(false).'),
        static_arp=Bool('Make static ARP entries for the leases. EdgeOS defaults to V(false).'),
        use_dnsmasq=Bool('Use dnsmasq instead of ISC DHCP. EdgeOS defaults to V(false).'),
        dynamic_dns_update=TrueFalse('Update DNS for the leases. EdgeOS defaults to V(false).',
                                     'dynamic-dns-update enable'),
        global_parameters=List('Lines for the configuration of the server. A complete list.')),
    dhcp_server_network=Object(
        'service dhcp-server shared-network-name {name}', 'a network of the DHCP server', name('network'),
        example=dict(name='LAN', authoritative=True, subnets=[
            dict(subnet='192.0.2.0/24', default_router='192.0.2.1', dns_server=['192.0.2.1'], lease=86400,
                 ranges=[dict(start='192.0.2.100', stop='192.0.2.200')],
                 static_mappings=[dict(name='nas', ip_address='192.0.2.5', mac_address='02:00:00:00:00:05')])]),
        description=description('network'), enabled=enabled('network'),
        authoritative=Bool('Refuse addresses that do not belong here. EdgeOS defaults to V(false).'),
        shared_network_parameters=List('Lines for the configuration of the network. A complete list.'),
        subnets=Table(
            'The subnets. A complete list.', 'subnet', 'subnet', 'Network with prefix length.',
            default_router=Str('Default router.'), dns_server=List('DNS servers.'), domain_name=Str('Domain name.'),
            lease=Int('Lease time in seconds. EdgeOS defaults to V(86400).'), ntp_server=List('NTP servers.'),
            time_server=List('Time servers.'), wins_server=List('WINS servers.'), smtp_server=List('SMTP servers.'),
            pop_server=List('POP3 servers.'), unifi_controller=Str('UniFi controller.'),
            bootfile_name=Str('Boot file.'), bootfile_server=Str('Server for the boot file.'),
            tftp_server_name=Str('TFTP server.'), server_identifier=Str('Server identifier.'),
            client_prefix_length=Int('Prefix length for the clients.'), time_offset=Str('Seconds from UTC.'),
            wpad_url=Str('Web proxy autodiscovery URL.'),
            ip_forwarding=TrueFalse('Tell the clients to forward packets.', 'ip-forwarding enable'),
            exclude=List('Addresses not to lease.'),
            subnet_parameters=List('Lines for the configuration of the subnet.'),
            static_route=Dict('Route for the clients.', destination_subnet=Str('Network.'), router=Str('Router.')),
            failover=Dict('Failover.', name=Str('Name of the peer relation.'), local_address=Str('Own address.'),
                          peer_address=Str('Address of the peer.'),
                          status=Str('Role.', choices=['primary', 'secondary'])),
            ranges=Table('Ranges to lease from.', 'start', 'start', 'First address.', stop=Str('Last address.')),
            static_mappings=Table(
                'Fixed addresses.', 'static-mapping', 'name', 'Name of the host.', enabled=enabled('mapping'),
                ip_address=Str('Address.'), mac_address=Str('MAC address.'),
                static_mapping_parameters=List('Lines for the configuration of the mapping.')))),
    dns_forwarding=Object(
        'service dns forwarding', 'the DNS forwarder',
        example=dict(cache_size=10000, listen_on=['bond0.4'], name_server=['192.0.2.3']),
        cache_size=Int('Names to cache, 0 to 10000. EdgeOS defaults to V(10000).'),
        listen_on=List('Interfaces to listen on. A complete list.'),
        except_interface=List('Interfaces not to listen on. A complete list.'),
        name_server=List('Servers to forward to. A complete list.'),
        dhcp=List('Interfaces to take DHCP name servers from. A complete list.'),
        system=Flag('Forward to the name servers of the system.'),
        force_public_dns_boost=Flag('Forward to 1.1.1.1, 8.8.8.8 and 9.9.9.9.'),
        options=List('Options for dnsmasq. A complete list.')),
    gui=Object(
        'service gui', 'the web interface', removable=False, example=dict(https_port=443, older_ciphers=False),
        http_port=Int('Port that redirects to HTTPS. EdgeOS defaults to V(80).'),
        https_port=Int('HTTPS port. EdgeOS defaults to V(443).'),
        older_ciphers=Bool('Allow old ciphers. EdgeOS defaults to V(true).'),
        listen_address=List(ADDRESSES), cert_file=Str('File with the certificate and private key (PEM).'),
        ca_file=Str('File with intermediate certificates.'), dh_file=Str('File with DH parameters.')),
    ssh=Object(
        'service ssh', 'the SSH service', removable=False,
        note='The modules connect over SSH. Use O(confirm_timeout) when you change it.',
        example=dict(port=22, listen_address=['192.0.2.1'], password_authentication=False),
        port=Int('Port. EdgeOS defaults to V(22).'),
        protocol_version=Str('Protocol version. EdgeOS defaults to V(v2); V(v1) is insecure.',
                             choices=['v1', 'v2', 'all']),
        listen_address=List(ADDRESSES),
        password_authentication=NoFlag('Allow sign-in with a password.', 'disable-password-authentication',
                                       no_log=False),
        host_validation=NoFlag('Check the name of the client in DNS.', 'disable-host-validation'),
        allow_root=Flag('Allow root to sign in.')),
    lldp=Object(
        'service lldp', 'the LLDP service',
        example=dict(management_address='192.0.2.1', interfaces=[dict(interface='all')]),
        management_address=Str('Address to announce.'),
        legacy_protocols=List('Protocols of other vendors to listen for.', choices=['cdp', 'edp', 'fdp', 'sonmp']),
        interfaces=Table('Interfaces. A complete list.', 'interface', 'interface', 'Interface, or V(all).',
                         enabled=enabled('interface'))),
    snmp=Object(
        'service snmp', 'the SNMP service',
        example=dict(location='Office', communities=[
            dict(name='{{ vault_snmp_community }}', authorization='ro', client=['192.0.2.20'])]),
        contact=Str('Contact.'), location=Str('Location.'), description=Str('Description.'),
        communities=Table('Communities. A complete list.', 'community', 'name',
                          'Name of the community. It works as a password.', secret_key=True,
                          authorization=Str('Access. EdgeOS defaults to V(ro).', choices=['ro', 'rw']),
                          client=List('Addresses that may ask. Without these and O(communities[].network), any may.'),
                          network=List('Networks that may ask.')),
        listen_addresses=Table('Addresses to listen on. A complete list.', 'listen-address', 'address', 'Address.',
                               port=Int('Port. EdgeOS defaults to V(161).'),
                               interface=Str('Interface, for a link-local IPv6 address.')),
        ignore_interface=List('Interfaces to leave out, by the start of their name. A complete list.'),
        v3=since('2.1.0', snmp_v3()),
        trap_source=Str('Source address of traps.'),
        trap_targets=Table('Where to send traps. A complete list.', 'trap-target', 'address', 'Address.',
                           community=Secret('Community for the traps.'), port=Int('Port.'))),
    unms=Object(
        'service unms', 'the connection to UISP (UNMS)', example=dict(connection='{{ vault_unms_connection }}'),
        enabled=enabled('connection'), connection=Secret('Connection string from UISP. It holds a key.'),
        lldp=NoFlag('LLDP for UISP. EdgeOS defaults to V(true).', 'lldp disable')),
    webproxy=Object(
        'service webproxy', 'the web proxy',
        example=dict(cache_size=0, listen_addresses=[dict(address='192.0.2.1', port=3128, transparent=False)]),
        administrator=Str('Mail address of the administrator.'), append_domain=Str('Domain for names without a dot.'),
        default_port=Int('Port. EdgeOS defaults to V(3128).'), enable_access_log=Flag('Log requests.'),
        cache_size=Int('Disk cache in MB. EdgeOS defaults to V(0), no cache.'),
        mem_cache_size=Int('Memory cache in MB. EdgeOS defaults to V(5).'),
        minimum_object_size=Int('Smallest object to cache, in KB.'),
        maximum_object_size=Int('Largest object to cache, in KB.'),
        reply_body_max_size=Int('Largest reply, in KB.'), reply_block_mime=List('MIME types to block. A complete list.'),
        domain_block=List('Domains to block. A complete list.'),
        domain_noncache=List('Domains not to cache. A complete list.'),
        proxy_bypass=List('Destinations that bypass the transparent proxy. A complete list.', no_log=False),
        proxy_bypass_source=List('Sources that bypass the transparent proxy. A complete list.', no_log=False),
        listen_addresses=Table('Addresses to listen on. A complete list.', 'listen-address', 'address', 'Address.',
                               port=Int('Port.'),
                               transparent=NoFlag('Catch web traffic without settings in the clients. EdgeOS defaults '
                                                  'to V(true).', 'disable-transparent')),
        url_filtering=Dict(
            'URL filtering.', enabled=enabled('filter'),
            squidguard=Dict(
                'SquidGuard. Its rules, source groups and time periods have no options here.',
                default_action=Str('What to do with other sites. EdgeOS defaults to V(allow).',
                                   choices=['allow', 'block']),
                redirect_url=Str('Where to send blocked requests.'),
                block_category=List('Categories to block. A complete list.'),
                allow_category=List('Categories to allow. A complete list.'),
                local_block=List('Sites to block. A complete list.'),
                local_block_keyword=List('Words to block. A complete list.', no_log=False),
                local_block_url=List('URLs to block. A complete list.'),
                local_ok=List('Sites to allow. A complete list.'),
                local_ok_url=List('URLs to allow. A complete list.'),
                log=List('Categories to log. A complete list.'),
                allow_ipaddr_url=Flag('Allow URLs with an address instead of a name.'),
                enable_safe_search=Flag('Force safe search.'),
                update_hour=Int('Hour of the daily update of the lists, 0 to 23.', 'auto-update update-hour')))),

    # System
    system=Object(
        'system', 'the basic system settings', removable=False,
        example=dict(host_name='router', domain_name='example.net', time_zone='Europe/Stockholm',
                     name_server=['192.0.2.3']),
        host_name=Str('Host name.'), domain_name=Str('Domain name.'), time_zone=Str('Time zone.'),
        name_server=List('DNS servers. A complete list.'),
        ipv6=Dict('IPv6.', disable=Flag('No IPv6 addresses on any interface.'),
                  disable_forwarding=Flag('No IPv6 forwarding.'),
                  strict_dad=Flag('No IPv6 on an interface with a duplicate address.')),
        analytics_handler=Dict('Reports to Ubiquiti.', send_analytics_report=TrueFalse('Send usage reports.')),
        crash_handler=Dict('Crashes.', send_crash_report=TrueFalse('Send crash reports to Ubiquiti.'),
                           save_core_file=TrueFalse('Keep core files.'))),
    login_user=Object(
        'system login user {name}', 'a user', name('user'),
        note='Make sure that another administrator can sign in before you remove a user.',
        example=dict(name='alice', level='admin', authentication=dict(public_keys=[
            dict(name='alice@example.net', type='ssh-ed25519', key='AAAAC3NzaC1lZDI1NTE5AAAAIExample')])),
        full_name=Str('Full name.'), level=Str('Rights. EdgeOS defaults to V(admin).', choices=['admin', 'operator']),
        group=List('More groups. A complete list.'), home_directory=Str('Home directory.'),
        authentication=Dict(
            'How the user signs in.',
            encrypted_password=Secret('Hash of the password.'),
            public_keys=Table('SSH keys. A complete list.', 'public-keys', 'name', 'Name of the key.',
                              key=Str('Public key, base64.', no_log=False), options=Str('Options for the key.'),
                              type=Str('Type of key.', choices=[
                                  'ssh-ed25519', 'ssh-rsa', 'ssh-dss', 'ecdsa-sha2-nistp256', 'ecdsa-sha2-nistp384',
                                  'ecdsa-sha2-nistp521'])))),
    ntp=Object(
        'system ntp', 'the time servers', example=dict(servers=[dict(server='192.0.2.3', prefer=True)]),
        servers=Table('Servers. A complete list.', 'server', 'server', 'Address or name.',
                      prefer=Flag('Prefer this server.'), noselect=Flag('Do not use this server.'),
                      preempt=Flag('The server may be dropped for a better one.'))),
    static_host=Object(
        'system static-host-mapping host-name {name}', 'a static host name', name('host'),
        example=dict(name='nas.example.net', inet=['192.0.2.5'], alias=['nas']),
        inet=List('Addresses. A complete list.'), alias=List('Other names. A complete list.')),
    syslog=Object(
        'system syslog', 'the system log',
        example=dict(hosts=[dict(host='192.0.2.20', facilities=[dict(facility='all', level='info')])]),
        **{'global': Dict('The log on the router.', facilities=facilities(),
                          archive=Dict('Rotation.', files=Int('Files to keep. EdgeOS defaults to V(5).'),
                                       size=Int('Size in KB. EdgeOS defaults to V(250).'))),
           'console': Dict('The console.', facilities=facilities()),
           'hosts': Table('Log servers. A complete list.', 'host', 'host', 'Address or name, with C(:port) if needed.',
                          facilities=facilities()),
           'files': Table('Log files. A complete list.', 'file', 'file', 'Name of the file.', facilities=facilities(),
                          archive=Dict('Rotation.', files=Int('Files to keep.'), size=Int('Size in KB.'))),
           'users': Table('Users whose terminal gets messages. A complete list.', 'user', 'user', 'User.',
                          facilities=facilities())}),
    flow_accounting=Object(
        'system flow-accounting', 'flow accounting',
        example=dict(interface=['eth0'], netflow=dict(version='9', servers=[dict(server='192.0.2.20', port=2055)])),
        interface=List('Interfaces to account. A complete list.'),
        ingress_capture=Str('Where to look at incoming packets. EdgeOS defaults to V(pre-dnat).',
                            choices=['pre-dnat', 'post-dnat']),
        memory_table=NoFlag('Keep the flows in memory on the router.', 'disable-memory-table'),
        facility=Str('Syslog facility. EdgeOS defaults to V(daemon).', 'syslog-facility'),
        aggregate=since('2.1.0', Dict(
            'Fields that make a flow.',
            ingress=List('For incoming packets. A complete list.', choices=[
                'in-intf', 'src-mac', 'dst-mac', 'src-ip', 'dst-ip', 'protocol', 'src-port', 'dst-port', 'tos', 'flows']),
            egress=List('For outgoing packets. A complete list.', choices=[
                'in-intf', 'out-intf', 'src-mac', 'src-ip', 'dst-ip', 'protocol', 'src-port', 'dst-port', 'tos',
                'flows']))),
        sflow=since('2.1.0', Dict(
            'sFlow export.', agent_address=Str('IPv4 address of the agent, or V(auto), the default of EdgeOS.'),
            sampling_rate=Int('Account 1 in this many packets.'),
            servers=Table('Collectors. A complete list.', 'server', 'server', 'IPv4 address.',
                          port=Int('Port. EdgeOS defaults to V(6343).')))),
        unms=since('2.1.0', Dict('Flow accounting for UISP.', exclude=Str('Hosts to leave out, separated by commas.'),
                                 subnets=Str('Networks to account, separated by commas.'))),
        netflow=Dict(
            'NetFlow export.', version=Str('Version. EdgeOS defaults to V(5).', choices=['1', '5', '9', '10']),
            mode=Str('Tool. EdgeOS defaults to V(daemon).', choices=['daemon', 'kern']),
            engine_id=Int('Engine ID, 0 to 255.'),
            enable_egress=Dict('Outgoing packets too. V({}) is enough to turn this on.', presence=True,
                               engine_id=Int('Engine ID, 0 to 255.')),
            sampling_rate=Int('Account 1 in this many packets.'),
            servers=Table('Collectors. A complete list.', 'server', 'server', 'Address or name.',
                          port=Int('Port. EdgeOS defaults to V(2055).')),
            timeout=Dict('Timeouts in seconds.', expiry_interval=Int('Between scans.'), flow_generic=Int('Any flow.'),
                         icmp=Int('ICMP.'), max_active_life=Int('Longest life of a flow.'),
                         tcp_fin=Int('TCP after FIN.'), tcp_generic=Int('TCP.'), tcp_rst=Int('TCP after RST.'),
                         udp=Int('UDP.')))),
    offload=Object(
        'system offload', 'hardware offload', removable=False,
        example=dict(ipsec=True, ipv4=dict(forwarding=True, vlan=True)),
        hwnat=Bool('Offload NAT (EdgeRouter X only).'), ipsec=Bool('Offload IPsec.'),
        flow_lifetime=Int('Life of a flow in seconds.'),
        ipv4=offload('IPv4', 'forwarding', 'bonding', 'GRE', 'PPPoE', 'VLAN'),
        ipv6=offload('IPv6', 'forwarding', 'bonding', 'PPPoE', 'VLAN')),
    package_repository=Object(
        'system package repository {name}', 'a package repository', name('repository'),
        example=dict(name='stretch', url='http://archive.debian.org/debian/', distribution='stretch',
                     components='main contrib non-free'),
        description=description('repository'), url=Str('URL.'), distribution=Str('Distribution.'),
        components=Str('Components, separated by spaces.'), username=Str('User name.'), password=Secret('Password.')),
    traffic_analysis=Object(
        'system traffic-analysis', 'traffic analysis', example=dict(dpi=False, export=False),
        dpi=Bool('Deep packet inspection.'), export=Bool('Export the results.'),
        custom_categories=Table('Your own categories. A complete list.', 'custom-category', 'name', 'Name.',
                                application=List('Applications.', 'name')),
        signature_update=Dict('Updates of the signatures.', enabled=enabled('update'),
                              update_hour=Int('Hour of the day, 0 to 23.'))),
    traffic_control=Object(
        'traffic-control optimized-queue', 'the optimized queue',
        note='The advanced queue has a module of its own. Smart queues have none.', example=dict(policy=['global']),
        policy=List('Policies.', choices=['global', 'queues'])),
    traffic_control_advanced_queue=Object(
        'traffic-control advanced-queue', 'the advanced queue', added='2.1.0',
        note='This is one object, because EdgeOS checks the queues, their types and the filters together.',
        example=dict(root_queues=[dict(number=1, attach_to='eth0', bandwidth='100mbit', default=11)],
                     leaf_queues=[dict(number=10, parent='1', bandwidth='20mbit', priority=0, queue_type='VOICE'),
                                  dict(number=11, parent='1', bandwidth='80mbit')],
                     fq_codel=[dict(name='VOICE', limit=600)],
                     filters=[dict(number=1, attach_to='1', target='10', ip=dict(dscp=46))]),
        root_queues=queue('root', attach_to=Str('Interface, or V(global), the default of EdgeOS.'),
                          default=Int('Leaf queue for packets that no filter matched.')),
        branch_queues=child_queue('branch'),
        leaf_queues=child_queue('leaf', ceiling=Str('Highest bandwidth.'), burst=burst(),
                                queue_type=Str('Name of the queue type.')),
        filters=Table('Which packets go to which leaf queue. A complete list.', 'filters match', 'number',
                      'Filter number, 1 to 65535.', 'int',
                      description=description('filter'),
                      attach_to=Str('Queue that has the filter. EdgeOS needs it.'),
                      target=Str('Leaf queue for the packets. EdgeOS needs it.'),
                      interface=Str('Interface the packet came in on.'),
                      mark=Str('Packet mark, 0 to 255 or C(value/mask) in hexadecimal.'),
                      application=Dict('Application (deep packet inspection).', match=True,
                                       category=Str('Category.'), custom_category=Str('Your own category.')),
                      ether=Dict('Ethernet header.', match=True, source=Str('Source MAC address.'),
                                 destination=Str('Destination MAC address.'), protocol=Str('Protocol.')),
                      ip=Dict('IPv4 header.', match=True, dscp=Int('DiffServ code point, 0 to 63.'),
                              protocol=Int('Protocol number.'),
                              source=queue_match('source'), destination=queue_match('destination'))),
        fq_codel=queue_types('fq-codel', 'Fair queueing with controlled delay',
                             ecn=Bool('Mark packets instead of dropping them.'), flows=Int('Number of flows.'),
                             interval=Str('Time before packets are dropped, V(1ms) to V(20s).'),
                             limit=Int('Packets in the queue.'), quantum=Int('Bytes for each turn, 256 to 65535.'),
                             target=Str('Delay that is acceptable, V(10us) to V(10s).')),
        hfq=queue_types('hfq', 'Host fairness queueing', description=description('queue type'), burst=burst(),
                        host_identifier=Str('Tell hosts apart by source (V(sip)) or destination (V(dip)).',
                                            choices=['sip', 'dip']),
                        max_rate=Str('Highest bandwidth for each host.'), subnet=Str('Network of the hosts.')),
        pfifo=queue_types('pfifo', 'First in, first out', limit=Int('Packets in the queue.')),
        sfq=queue_types('sfq', 'Stochastic fairness queueing', description=description('queue type'),
                        hash_interval=Int('Seconds between new hashes.'),
                        queue_limit=Int('Packets in the queue, 1 to 127.'))),
    custom_attribute=Object(
        'custom-attribute {name}', 'a custom attribute', name('attribute'), example=dict(name='site', value='office'),
        value=Str('Value.')),

    # VPN
    vpn_ipsec=Object(
        'vpn ipsec', 'the global IPsec settings', removable=False,
        note='Site-to-site tunnels have modules of their own. The IKEv2 remote access server has none.',
        example=dict(auto_firewall_nat_exclude=True),
        allow_access_to_local_interface=Bool('Let remote networks reach the router itself.'),
        auto_firewall_nat_exclude=Bool('Open the firewall and skip NAT for the tunnels. EdgeOS defaults to V(false).'),
        disable_uniqreqids=Flag('Do not require unique IDs.'),
        ipsec_interface=List('Interfaces for IPsec. Deprecated in EdgeOS. A complete list.',
                             'ipsec-interfaces interface'),
        logging=since('2.1.0', Dict(
            'Logging.', log_level=Int('Level. EdgeOS defaults to V(0).', choices=[0, 1, 2]),
            log_modes=List('Parts to log. A complete list.', choices=[
                'dmn', 'mgr', 'ike', 'chd', 'job', 'cfg', 'knl', 'net', 'asn', 'enc', 'lib', 'esp', 'tls', 'tnc', 'imc',
                'imv', 'pts'])))),
    vpn_ipsec_esp_group=Object(
        'vpn ipsec esp-group {name}', 'an ESP group', name('group'), added='2.1.0',
        example=dict(name='OFFICE', lifetime=3600, pfs='dh-group19',
                     proposals=[dict(number=1, encryption='aes256gcm128', hash='sha256')]),
        compression=Bool('Compression. EdgeOS defaults to V(false).'),
        lifetime=Int('Lifetime in seconds, 30 to 86400. EdgeOS defaults to V(3600).'),
        mode=Str('Mode. EdgeOS defaults to V(tunnel).', choices=['tunnel', 'transport']),
        pfs=Str('Perfect forward secrecy, V(enable) with the group of IKE. EdgeOS defaults to V(enable).',
                choices=['enable', 'disable'] + ['dh-group%d' % group for group in DH_GROUPS]),
        proposals=proposals(ENCRYPTION + ['null'])),
    vpn_ipsec_ike_group=Object(
        'vpn ipsec ike-group {name}', 'an IKE group', name('group'), added='2.1.0',
        example=dict(name='OFFICE', key_exchange='ikev2', lifetime=28800,
                     dead_peer_detection=dict(action='restart', interval=30, timeout=120),
                     proposals=[dict(number=1, dh_group=19, encryption='aes256gcm128', hash='sha256')]),
        dead_peer_detection=Dict('What to do when the peer is silent.',
                                 action=Str('Action. EdgeOS defaults to V(hold).', choices=['hold', 'clear', 'restart']),
                                 interval=Int('Seconds between tests, 15 to 86400. EdgeOS defaults to V(30).'),
                                 timeout=Int('Seconds of silence, 30 to 86400. EdgeOS defaults to V(120).')),
        ikev2_reauth=YesNo('Authenticate again at each new key. EdgeOS defaults to V(false).'),
        key_exchange=Str('Version of IKE. EdgeOS defaults to V(ikev1).', choices=['ikev1', 'ikev2'], no_log=False),
        lifetime=Int('Lifetime in seconds, 30 to 86400. EdgeOS defaults to V(28800).'),
        mode=Str('Mode of IKEv1.', choices=['main', 'aggressive']),
        proposals=proposals(ENCRYPTION, dh_group=Int('Diffie-Hellman group. EdgeOS defaults to V(2).',
                                                     choices=DH_GROUPS))),
    vpn_ipsec_site_to_site_peer=Object(
        'vpn ipsec site-to-site peer {peer}', 'a site-to-site VPN peer',
        dict(peer=Str('Address or name of the peer, or C(@) with its ID.')), added='2.1.0',
        note='Declare the groups first, with M(lemchenet.edgeos.edgeos_vpn_ipsec_ike_group) and '
             'M(lemchenet.edgeos.edgeos_vpn_ipsec_esp_group). Use either O(tunnels) or O(vti).',
        example=dict(peer='203.0.113.1', description='Office', local_address='192.0.2.1', ike_group='OFFICE',
                     authentication=dict(mode='pre-shared-secret', pre_shared_secret='{{ vault_office_secret }}'),
                     tunnels=[dict(number=1, esp_group='OFFICE', local=dict(prefix='198.51.100.0/25'),
                                   remote=dict(prefix='198.51.100.128/25'))]),
        description=description('peer'),
        authentication=Dict(
            'How the peers know each other.',
            mode=Str('Method. EdgeOS defaults to V(pre-shared-secret).', choices=['pre-shared-secret', 'rsa', 'x509']),
            pre_shared_secret=Secret('Pre-shared secret.'), id=Str('Own ID.'), remote_id=Str('ID of the peer.'),
            rsa_key_name=Str('Name of the RSA key of the peer.', no_log=False),
            x509=Dict('Certificates, as files in C(/config/auth).', ca_cert_file=Str('CA certificate.'),
                      cert_file=Str('Own certificate.'), crl_file=Str('Revocation list.'),
                      key_file=Str('Own private key.', 'key file', no_log=False),
                      key_password=Secret('Password of the private key.', 'key password'))),
        connection_type=Str('Whether to start the connection. EdgeOS defaults to V(initiate).',
                            choices=['initiate', 'respond']),
        default_esp_group=Str('ESP group for tunnels without one.'),
        dhcp_interface=Str('Interface with a DHCP address to use, instead of O(local_address).'),
        force_encapsulation=Bool('Always use UDP encapsulation.'), ike_group=Str('IKE group. EdgeOS needs it.'),
        ikev2_reauth=Str('Authenticate again at each new key. Quote V(yes) and V(no). EdgeOS defaults to V(inherit).',
                         choices=['yes', 'no', 'inherit']),
        local_address=Str('Own address, V(any) or V(default).'),
        tunnels=Table('Tunnels between networks. A complete list.', 'tunnel', 'number', 'Tunnel number.', 'int',
                      enabled=enabled('tunnel'), esp_group=Str('ESP group.'),
                      allow_nat_networks=Bool('Allow NAT networks. EdgeOS defaults to V(false).'),
                      allow_public_networks=Bool('Allow public networks. EdgeOS defaults to V(false).'),
                      protocol=Str('Protocol to encrypt.'), local=tunnel_end('local'), remote=tunnel_end('remote')),
        vti=Dict('Send traffic by route through a tunnel interface.',
                 bind=Str('Interface, declared with M(lemchenet.edgeos.edgeos_interface_vti).'),
                 esp_group=Str('ESP group.'))),
    vpn_l2tp_remote_access=Object(
        'vpn l2tp remote-access', 'the L2TP server',
        example=dict(outside_address='192.0.2.1', client_ip_pool=dict(start='198.51.100.10', stop='198.51.100.50'),
                     authentication=dict(mode='local', local_users=[
                         dict(username='alice', password='{{ vault_l2tp_alice }}')]),
                     ipsec_settings=dict(authentication=dict(
                         mode='pre-shared-secret', pre_shared_secret='{{ vault_l2tp_pre_shared_secret }}'))),
        description=description('server'), outside_address=Str('Address that clients connect to.'),
        dhcp_interface=Str('Interface with a DHCP address that clients connect to.'),
        outside_nexthop=Str('Next hop to the clients.'), local_ip=Str('Own address in the tunnel.'),
        mtu=Int('MTU, 128 to 16384.'), idle=Int('Seconds before an idle client is dropped. EdgeOS defaults to V(1800).'),
        allow_multiple_clients_from_same_nat=Bool('Allow several clients behind the same NAT.'),
        client_ip_pool=Dict('Addresses for the clients.', start=Str('First address.'), stop=Str('Last address.')),
        dns_servers=Dict('DNS servers for the clients.', server_1=Str('First server.'), server_2=Str('Second server.')),
        wins_servers=Dict('WINS servers for the clients.', server_1=Str('First server.'),
                          server_2=Str('Second server.')),
        authentication=Dict(
            'How users sign in.', mode=Str('Where the users are.', choices=['local', 'radius']),
            require=Str('Protocol to require.', choices=['pap', 'chap', 'mschap', 'mschap-v2']),
            local_users=Table('Users. A complete list.', 'local-users username', 'username', 'User name.',
                              password=Secret('Password.'), enabled=enabled('user'), static_ip=Str('Fixed address.')),
            radius_servers=radius('RADIUS servers. A complete list.')),
        ipsec_settings=Dict(
            'IPsec.',
            authentication=Dict(
                'How the tunnel is authenticated.',
                mode=Str('Method.', choices=['pre-shared-secret', 'x509']),
                pre_shared_secret=Secret('Pre-shared secret.'),
                x509=Dict('Certificates, as files in C(/config/auth).', ca_cert_file=Str('CA certificate.'),
                          crl_file=Str('Revocation list.'), server_cert_file=Str('Certificate of the server.'),
                          server_key_file=Str('Private key of the server.', no_log=False),
                          server_key_password=Secret('Password of the private key.'))),
            ike_lifetime=Int('IKE lifetime in seconds. EdgeOS defaults to V(3600).'),
            lifetime=Int('ESP lifetime in seconds. EdgeOS defaults to V(3600).'),
            fragmentation=Bool('Fragmentation for Windows clients. EdgeOS defaults to V(false).'))),
)
