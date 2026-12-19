import re
import ipaddress
import json

from ....utils.config.parser import get
from ....utils.core import colors
from ....utils.core.commands import run_command_output, run_command

def get_port_gateway(port, gateway_ip):
    for network in port.get("networks", []):
        try:
            interface = ipaddress.ip_interface(network)
            if ipaddress.ip_address(gateway_ip) in interface.network:
                return str(interface.ip)

        except ValueError:
            continue
    return None

def update_static_mac_binding(gateway_ip, gateway_mac, logical_port):
    bindings = get_ovn_static_mac_bindings()

    for binding in bindings:
        if binding["ip"] == gateway_ip and binding["logical_port"] == logical_port:
            if binding["mac"].lower() == gateway_mac.lower():
                return True
            return run_command(["ovn-nbctl", "set", "Static_MAC_Binding", binding["_uuid"], f'mac="{gateway_mac}"'],
                message=f"Updating Gateway Static MAC binding for logical port '{logical_port}'") is not False

    return run_command(["ovn-nbctl", "create", "Static_MAC_Binding", f"ip={gateway_ip}", f'mac="{gateway_mac}"', f"logical_port={logical_port}"], 
                       message=f"Creating Gateway Static MAC binding for logical port '{logical_port}'") is not False

def parse_ovsdb_value(value):

    if not isinstance(value, list) or len(value) != 2:
        return value

    ovs_type, data = value

    if ovs_type in ("uuid", "named-uuid"):
        return data
    if ovs_type == "set":
        return [parse_ovsdb_value(v) for v in data]

    if ovs_type == "map":
        return { k: v for k, v in data}

    return value

def get_ovn_external_router_ports():
    try:
        data = json.loads(run_command_output(["ovn-nbctl", "--format=json", "--columns=name,mac,networks,external_ids",
            "list", "Logical_Router_Port"]))

        headings = data["headings"]
        rows = data["data"]

        ports = []

        for row in rows:
            port = { key: parse_ovsdb_value(value) for key, value in zip(headings, row)}

            external_ids = port.get("external_ids", {})
            is_external = str(
                external_ids.get("neutron:is_ext_gw", "")).strip().lower() == "true"
            if is_external:
                networks = port.get("networks", [])
                if isinstance(networks, str):
                    networks = [networks]

                port["networks"] = networks
                ports.append(port)
        return ports
    except (ValueError, KeyError, TypeError) as error:
        return []

def get_ovn_static_mac_bindings():
    try:
        data = json.loads(run_command_output(["ovn-nbctl", "--format=json", "--columns=_uuid,ip,logical_port,mac",
            "list", "Static_MAC_Binding"]))

        headings = data["headings"]
        rows = data["data"]

        bindings = []

        for row in rows:
            binding = { key: parse_ovsdb_value(value)
                for key, value in zip(headings, row)}
            bindings.append(binding)
        return bindings
    except (ValueError, KeyError, TypeError) as error:
        return []

def get_router_gateway_ports(gateway_ip):
    gw = ipaddress.ip_address(gateway_ip)
    result = []

    namespaces = run_command_output(["ip", "netns", "list"]) or ""
    for line in namespaces.splitlines():
        ns = line.split()[0]
        if not ns.startswith("qrouter-"):
            continue
        addrs = run_command_output(["ip", "netns", "exec", ns, "ip", "-4", "-o", "addr", "show"]) or ""

        for addr_line in addrs.splitlines():
            m = re.search(r"\d+:\s+(qg-\S+)\s+inet\s+(\S+)", addr_line)
            if m and gw in ipaddress.ip_interface(m.group(2)).network:
                result.append((ns, m.group(1)))
    return result

def update_static_arp(gateway_ip, gateway_mac, namespace, device):
    return run_command(
        ["ip", "netns", "exec", namespace, "ip", "neigh", "replace",
         gateway_ip, "lladdr", gateway_mac, "dev", device, "nud", "permanent"],
        message=f"Setting static ARP for {gateway_ip} in {namespace}"
    ) is not False

def needs_gateway_fix(gateway_ip, gateway_mac, logical_port):
    bindings = get_ovn_static_mac_bindings()
    for binding in bindings:
        if (binding["ip"] == gateway_ip and binding["logical_port"] == logical_port):
            return binding["mac"].lower() != gateway_mac.lower()
    return True

def get_default_gateway():
    output = run_command_output(["ip", "-4", "route", "show", "default"])
    if not output:
        return None
    match = re.search(r"default via (\S+) dev (\S+)", output)
    if not match:
        return None
    return {"ip": match.group(1), "interface": match.group(2)}

def get_gateway_mac(gateway_ip, interface=None):
    command = ["ip", "-4", "neigh", "show", gateway_ip]

    if interface:
        command.extend(["dev", interface])
    output = run_command_output(command)

    if not output:
        return None
    match = re.search(r"lladdr ([0-9a-fA-F:]{17})", output)
    if not match:
        return None
    mac = match.group(1).lower()
    if mac == "00:00:00:00:00:00":
        return None
    return mac

def get_gateway_interface():
    gateway = get_default_gateway()

    print(f"DEBUG: Default gateway: {gateway}")

    if not gateway:
        print(f"{colors.RED}ERROR: Unable to detect the default gateway.{colors.RESET}")
        return None

    gateway_mac = get_gateway_mac(gateway["ip"], gateway["interface"])

    print(f"DEBUG: Gateway MAC: {gateway_mac}")

    if not gateway_mac:
        print(f"{colors.RED}ERROR: Unable to resolve gateway MAC address for {gateway['ip']} on {gateway['interface']}.{colors.RESET}")
        return None

    gateway["mac"] = gateway_mac
    return gateway

def fix_gateways(config):

    neutron_driver = get(config, "neutron.DRIVER")

    gateway = get_gateway_interface()

    if not gateway:
        print(f"{colors.RED}ERROR: Unable to detect the default gateway or its MAC address.{colors.RESET}")
        return False

    if neutron_driver == "ovn":
        ports = get_ovn_external_router_ports()

        if not ports:
            print(f"{colors.RED}ERROR: No external OVN router ports found.{colors.RESET}")
            return False

        updated = 0
        skipped = 0

        for port in ports:
            gateway_port_ip = get_port_gateway(port, gateway["ip"])

            if not gateway_port_ip:
                skipped += 1
                continue

            gateway_ip = gateway["ip"]

            if update_static_mac_binding(gateway_ip, gateway["mac"], port["name"]):
                updated += 1
            else:
                print(f"{colors.RED}ERROR: Failed to update Static MAC binding for logical port '{port['name']}'.{colors.RESET}")
                return False

    elif neutron_driver == "ovs":
        router_ports = get_router_gateway_ports(gateway["ip"])

        if not router_ports:
            print(f"{colors.RED}ERROR: No matching router gateway interfaces found.{colors.RESET}")
            return False

        for ns, dev in router_ports:
            if not update_static_arp(gateway["ip"], gateway["mac"], ns, dev):
                print(f"{colors.RED}ERROR: Failed to configure static ARP for {gateway['ip']} on interface '{dev}' in namespace '{ns}'.{colors.RESET}")
                return False
    return True