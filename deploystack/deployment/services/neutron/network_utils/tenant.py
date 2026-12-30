import json

from .....utils.core.commands import os_run, os_run_output
from .....utils.config.parser import get
from .....utils.core.system_utils import is_debian

from .....utils.core import colors
 
OVERLAY_TYPES = ("geneve", "vxlan")
VALID_TENANT_TYPES = ("geneve", "vxlan", "vlan", "flat")

def get_tenant_types(config, default="geneve"):

    types = get(config, "neutron.tenant_network.TYPES", None)

    if not types:
        legacy = get(config, "neutron.tenant_network.TYPE", None)
        types = [legacy] if legacy else [default]

    if isinstance(types, str):
        types = [t.strip() for t in types.split(",") if t.strip()]

    return list(dict.fromkeys(str(t).lower() for t in types))

def get_vlan_ranges(config):
    return get(config, "neutron.tenant_network.VLAN_RANGES", []) or []

def get_tenant_networks(config, legacy_type):

    networks = get(config, "neutron.tenant_network.networks", None)

    if networks is None:
        return [{
            "name": "internal",
            "type": legacy_type,
            "subnet_cidr": "10.0.0.0/24",
            "gateway": "10.0.0.1",
            "allocation_pool": {"start": "10.0.0.10", "end": "10.0.0.200"},
            "dns_servers": ["8.8.8.8"],
            "enable_dhcp": True,
            "router": "internal_router",
        }]
 
    return networks

def build_type_drivers(tenant_types):
    drivers = ["flat", "vlan", "local"]
    for t in tenant_types:
        if t not in drivers:
            drivers.append(t)
    return ",".join(drivers)

def build_bridge_mappings(config):

    mappings = {}

    for n in get(config, "neutron.provider_networks", []) or []:
        if n.get("type") == "local" or not n.get("bridge"):
            continue

        physnet = n.get("physnet") or n["name"]
        mappings[physnet] = n["bridge"]

    for v in get_vlan_ranges(config):
        physnet = v.get("physnet")
        bridge = v.get("bridge")

        if not physnet or not bridge:
            continue

        mappings[physnet] = bridge

    # Tenant networks (flat / vlan)
    for n in get_tenant_networks(config, "geneve"):

        if n.get("type") not in ("flat", "vlan"):
            continue

        physnet = n.get("physnet")
        bridge = n.get("bridge")

        if not physnet or not bridge:
            continue

        mappings[physnet] = bridge

    return ",".join(
        f"{physnet}:{bridge}"
        for physnet, bridge in mappings.items()
    )

def build_network_vlan_ranges(config):

    entries = {}

    for n in get(config, "neutron.provider_networks", []) or []:

        if n.get("type") != "vlan":
            continue

        physnet = n.get("physnet") or n["name"]
        vlan_range = n.get("vlan_range")

        entries[physnet] = vlan_range

    for v in get_vlan_ranges(config):

        physnet = v.get("physnet")
        vlan_range = v.get("range")

        if not physnet or not vlan_range:
            continue

        entries[physnet] = vlan_range

    return ",".join(
        f"{physnet}:{vlan_range}" if vlan_range else physnet
        for physnet, vlan_range in entries.items()
    )

def merge_tenant_bridges(config, bridges):

    merged = list(bridges or [])
    known = {b.get("name") for b in merged}

    tenant_networks = get_tenant_networks(config, "geneve")

    for n in tenant_networks:
        bridge = n.get("bridge")

        if bridge and bridge not in known:
            merged.append({
                "name": bridge,
                "port": n.get("port")
            })
            known.add(bridge)

    for v in get_vlan_ranges(config):
        bridge = v.get("bridge")

        if bridge and bridge not in known:
            merged.append({
                "name": bridge,
                "port": v.get("port")
            })
            known.add(bridge)

    return merged

def _provider_args(net):
    net_type = net["type"]

    if net_type == "local":
        return ["--provider-network-type", "local"]

    if net_type in OVERLAY_TYPES:
        return ["--provider-network-type", net_type]

    if net_type == "flat":
        return ["--provider-network-type", "flat",
            "--provider-physical-network", net["physnet"]]

    if net_type == "vlan":
        args = [
            "--provider-network-type", "vlan",
            "--provider-physical-network", net["physnet"]]

        if net.get("segmentation_id") is not None:
            args += ["--provider-segment", str(net["segmentation_id"])]

        return args

    raise ValueError(f"Unsupported network type: {net_type}")

def _ensure_router(router, subnet_name, public_network_name, env):

    gateway_field = "external_gateways" if is_debian() else "external_gateway_info"

    gateways = json.loads(os_run_output(["openstack", "router", "show", router, "-f", "json", "-c", gateway_field], env=env))
    gateway_info = gateways.get(gateway_field)

    current_network = gateway_info[0].get("network_id") if is_debian() and gateway_info else gateway_info.get("network_id") if gateway_info else None

    public_network_id = os_run_output(["openstack", "network", "show", public_network_name, "-f", "value", "-c", "id"], env=env).strip()

    if current_network != public_network_id:
        if not os_run(["openstack", "router", "set", router, "--external-gateway", public_network_name], f"Setting external gateway for router '{router}'...", env=env): return False

    subnet_id = os_run_output(["openstack", "subnet", "show", subnet_name, "-f", "value", "-c", "id"], env=env).strip()

    interfaces = json.loads(os_run_output(["openstack", "router", "show", router, "-f", "json", "-c", "interfaces_info"], env=env))
    attached = {i.get("subnet_id") for i in (interfaces.get("interfaces_info") or [])}

    if subnet_id not in attached:
        if not os_run(["openstack", "router", "add", "subnet", router, subnet_name], f"Attaching subnet '{subnet_name}' to router '{router}'...", env=env): return False

    return True

def create_tenant_networks(config, create_bridges, networks_list, subnets_list, routers_list, public_network_name, connect_routers, env, legacy_type="geneve"):

    tenant_networks = get_tenant_networks(config, legacy_type)

    if not tenant_networks:
        return True

    existing_networks = {n.get("Name") for n in networks_list}
    existing_subnets = {n.get("Name") for n in subnets_list}
    existing_routers = {n.get("Name") for n in routers_list}

    for net in tenant_networks:
        name = net["name"]
        subnet_name = f"{name}_subnet"

        network_type = net.get("type", legacy_type)

        print()

        if name in existing_networks:
            print(f"{colors.YELLOW}Network '{name}' already exists, skipping creation.{colors.RESET}")
        else:
            cmd = ["openstack", "network", "create"]
            if net.get("shared", True):
                cmd.append("--share")

            provider_net = {**net, "type": network_type}

            if create_bridges:
                cmd += _provider_args(provider_net) + [name]
            else:
                network_type = "local"
                cmd += [name]

            if not os_run(cmd, f"Creating tenant network '{name}' ({network_type})...", env=env) : return False

            existing_networks.add(name)

        if subnet_name in existing_subnets:
            print(f"{colors.YELLOW}Subnet '{subnet_name}' already exists, skipping creation.{colors.RESET}")
        else:
            cmd = ["openstack", "subnet", "create", "--network", name, "--subnet-range", net["subnet_cidr"]]

            if net.get("gateway"):
                cmd += ["--gateway", net["gateway"]]
            else:
                cmd += ["--gateway", "none"]

            pool = net.get("allocation_pool")
            if pool:
                cmd += ["--allocation-pool", f'start={pool["start"]},end={pool["end"]}']

            cmd.append("--dhcp" if net.get("enable_dhcp", True) else "--no-dhcp")

            for dns in net.get("dns_servers", []) or []:
                cmd += ["--dns-nameserver", dns]

            cmd.append(subnet_name)

            if not os_run(cmd, f"Creating subnet '{subnet_name}'...", env=env): return False

            existing_subnets.add(subnet_name)

        router = net.get("router")

        if not router:
            continue

        if router not in existing_routers:
            if not os_run(["openstack", "router", "create", router], f"Creating router '{router}'...", env=env): return False
            existing_routers.add(router)

        if connect_routers:
            if not _ensure_router(router, subnet_name, public_network_name, env): return False

    return True