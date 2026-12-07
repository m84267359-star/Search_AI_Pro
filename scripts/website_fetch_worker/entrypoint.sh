#!/bin/sh
set -eu

iptables -w 5 -P OUTPUT DROP
iptables -w 5 -P INPUT DROP
iptables -w 5 -P FORWARD DROP

iptables -w 5 -F OUTPUT
iptables -w 5 -F INPUT

ip6tables -w 5 -P OUTPUT DROP
ip6tables -w 5 -P INPUT DROP
ip6tables -w 5 -P FORWARD DROP

ip6tables -w 5 -F OUTPUT
ip6tables -w 5 -F INPUT

iptables -w 5 -A INPUT -m conntrack --ctstate ESTABLISHED -j ACCEPT

for network in 0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.0.0.0/24 192.0.2.0/24 192.88.99.0/24 192.168.0.0/16 198.18.0.0/15 198.51.100.0/24 203.0.113.0/24 224.0.0.0/4 240.0.0.0/4
do
    iptables -w 5 -A OUTPUT -d "$network" -j DROP
done

iptables -w 5 -A OUTPUT -d 1.1.1.1 -p udp --dport 53 -j ACCEPT
iptables -w 5 -A OUTPUT -d 1.1.1.1 -p tcp --dport 53 -j ACCEPT

iptables -w 5 -A OUTPUT -p tcp --dport 443 -j ACCEPT

exec setpriv --reuid=65532 --regid=65532 --clear-groups     --bounding-set=-all --inh-caps=-all --ambient-caps=-all     --no-new-privs python "$@"
