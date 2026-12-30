import os
import shutil
import uuid
import yaml
import ipaddress

import sys

from ...utils.network.net_utils import get_network_info
from ...utils.core.system_utils import has_hw_virtualization, get_free_loops, generate_password

from ...templates import OPENSTACK_CONFIG_TEMPLATE

from ...utils.core import colors

from .config import OpenStackConfig

config_file_path = ""

def _remove_empty(d):
    if isinstance(d, dict):
        return {k: _remove_empty(v) for k, v in d.items() if v != "" and v is not None}
    if isinstance(d, list):
        return [_remove_empty(i) for i in d if i != "" and i is not None]
    return d

def generate_config_file(target_directory: str) -> str:

    global config_file_path

    file_name: str = f"openstack-config-{uuid.uuid4().hex}.yaml"

    config_file_path = os.path.join(target_directory, file_name)
    
    script_dir = os.path.dirname(os.path.realpath(__file__))
    src_file = os.path.join(script_dir, OPENSTACK_CONFIG_TEMPLATE)
    shutil.copy(src_file, config_file_path)

    return config_file_path

def generate_openstack_config(config: OpenStackConfig):

    try:
        with open(config_file_path, "r") as f:
            config_dict = yaml.safe_load(f) or {}
    except FileNotFoundError:
        config_dict = {}

    info = get_network_info()
    iface = info["interface"]

    ip = info["ip"]
    netmask = info["netmask"]

    if config.default_gateway is None:
        gateway = info["gateway"]
    else:
        gateway = config.default_gateway

    ip_cidr = info["network_cidr"]
    network = info["network"]

    mgmt_iface = None

    mgmt_ip = None
    mgmt_ip_cidr = None
    mgmt_netmask = None

    last_ip = str(ipaddress.IPv4Address(ipaddress.IPv4Network(ip_cidr, strict=False).broadcast_address - 1))

    dns_list = []

    if config.nova_compute.nova_virt_type == "kvm" and has_hw_virtualization():
        virt_type = "kvm"
    else:
        virt_type = "qemu"

    start_ip = str(ipaddress.IPv4Address(int(ipaddress.IPv4Address(ip)) + 50))

    # Password
    config_dict.setdefault("passwords", {})
    for key in ["ADMIN_PASSWORD", "SERVICE_PASSWORD", "RABBITMQ_PASSWORD", "DATABASE_PASSWORD", "DEMO_PASSWORD"]:
        config_dict["passwords"][key] = generate_password()

    # Rete
    config_dict.setdefault("network", {})

    if config.os_mgmt_iface:
        try:
            mgmt_iface_info = get_network_info(interface_name=config.os_mgmt_iface)
        except ValueError:
            os.remove(config_file_path)

            print(f"{colors.RED}The '{config.os_mgmt_iface}' management interface does not have an assigned IPv4 address. Configure it (DHCP or static IP) before starting the deployment.{colors.RESET}")
            sys.exit(1)

        mgmt_iface = config.os_mgmt_iface
        mgmt_ip = mgmt_iface_info["ip"]
        mgmt_ip_cidr = mgmt_iface_info["network_cidr"]
        mgmt_netmask = mgmt_iface_info["netmask"]
    else:
        mgmt_iface = iface

        mgmt_ip = ip
        mgmt_ip_cidr = ip_cidr
        mgmt_netmask = netmask

    config_dict["network"]["HOST_IP"] = mgmt_ip
    config_dict["network"]["HOST_IP_NETMASK"] = mgmt_netmask
    config_dict["network"]["HOST_IP_CIDR"] = mgmt_ip_cidr

    if config.os_mgmt_gateway:
        config_dict["network"]["HOST_MGMT_GATEWAY"] = config.os_mgmt_gateway
    else:
        config_dict["network"]["HOST_DEFAULT_GATEWAY"] = gateway
    
    config_dict["network"]["HOST_MGMT_INTERFACE"] = mgmt_iface
    config_dict["network"]["HOST_DNS_SERVERS"] = "8.8.8.8,8.8.4.4"

    dns = config_dict["network"]["HOST_DNS_SERVERS"]

    if isinstance(dns, str):
        dns_list = [ip.strip() for ip in dns.split(",") if ip.strip()]
        config_dict["network"]["HOST_DNS_SERVERS"] = dns_list

    # Neutron
    config_dict.setdefault("neutron", {})
    config_dict["neutron"]["public_network"]["PUBLIC_SUBNET_CIDR"] = network

    config_dict["neutron"]["public_network"]["PUBLIC_SUBNET_RANGE_START"] = start_ip
    config_dict["neutron"]["public_network"]["PUBLIC_SUBNET_RANGE_END"] = last_ip
    config_dict["neutron"]["public_network"]["PUBLIC_SUBNET_GATEWAY"] = gateway
    config_dict["neutron"]["public_network"]["PUBLIC_SUBNET_DNS_SERVERS"] = dns_list
    
    config_dict["neutron"]["DRIVER"] = config.neutron_driver

    # Neutron OVS / OVN

    if config.neutron_driver == "ovs":
        config_dict["neutron"].setdefault("ovs", {})
        config_dict["neutron"]["ovs"]["CREATE_BRIDGES"] = "yes"
        config_dict["neutron"]["ovs"]["PUBLIC_BRIDGE_INTERFACE"] = iface
        config_dict["neutron"]["ovs"]["PUBLIC_BRIDGE"] = "br-ex"
        config_dict["neutron"]["ovs"]["TENANT_BRIDGE"] = "br-tenant"
        config_dict["neutron"]["ovs"]["TUNNEL_BRIDGE"] = "br-tun"

        config_dict["neutron"].pop("ovn", {})
    elif config.neutron_driver == "ovn":
        config_dict["neutron"].setdefault("ovn", {})
        config_dict["neutron"].pop("ovs", {})

    config_dict["neutron"].setdefault("ovn", {})
    if config.neutron_driver == "ovn":
        config_dict["neutron"]["ovn"].update({
            "CREATE_BRIDGES": "yes",
            "OVN_NB_PORT": 6641,
            "OVN_SB_PORT": 6642,
            "OVN_PUBLIC_BRIDGE_INTERFACE": iface,
            "OVN_PUBLIC_BRIDGE": "br-ex",
            "OVN_ENCAP_TYPE": "geneve",
            "OVN_L3_SCHEDULER": "leastloaded",
            "ENABLE_DISTRIBUTED_FLOATING_IP": False
        })
    else:
        config_dict["neutron"]["ovn"].update({
            "CREATE_BRIDGES": "",
            "OVN_NB_PORT": "",
            "OVN_SB_PORT": "",
            "OVN_PUBLIC_BRIDGE_INTERFACE": "",
            "OVN_PUBLIC_BRIDGE": "",
            "OVN_ENCAP_TYPE": "",
            "OVN_L3_SCHEDULER": "",
            "ENABLE_DISTRIBUTED_FLOATING_IP": ""
        })

    # Tenant network
    config_dict["neutron"].setdefault("tenant_network", {})
    config_dict["neutron"]["tenant_network"]["TYPES"] = ["geneve"] 
    config_dict["neutron"]["tenant_network"]["VNI_RANGE"] = "1:65536"

    config_dict["neutron"]["default_security_group"]["defaults"]["remote_ip_prefix"] = network

    # Provider networks
    #if neutron_driver == "ovs":
        #config_dict["neutron"]["provider_networks"] = [
        #    {"name": "public", "bridge": "br-ex", "type": "flat"},
        #    {"name": "internal", "bridge": "br-tenant", "type": "flat"}
        #]
    #else:
    config_dict["neutron"]["provider_networks"] = [
        {"name": "public", "bridge": "br-ex", "type": "flat"}
    ]

    # Cinder
    config_dict.setdefault("cinder", {})
    config_dict.setdefault("optional_services", {})

    if "cinder" not in config_dict:
        config_dict["cinder"] = {}

    config_dict["optional_services"]["INSTALL_MANILA"] = "yes" if config.install_manila else "no"
    config_dict["optional_services"]["INSTALL_CINDER"] = "yes" if config.install_cinder else "no"
    config_dict["optional_services"]["INSTALL_HEAT"] = "yes" if config.install_heat else "no"
    config_dict["optional_services"]["INSTALL_HORIZON"] = "yes" if  config.install_horizon else "no"

    if config.install_manila and config.install_cinder:
        cinder_loop, manila_loop = get_free_loops(count=2)
    elif config.install_manila and config.install_cinder == False:
        manila_loop = get_free_loops(count=1)[0]
    elif config.install_manila == False and config.install_cinder:     
        cinder_loop = get_free_loops(count=1)[0]

    if config.install_cinder:

        config_dict["cinder"]["ENABLED_BACKENDS"] = []
        config_dict["cinder"]["backends"] = {}

        if config.cinder.enable_backup:
            config_dict["cinder"]["ENABLE_CINDER_BACKUP"] = "yes"

            config_dict["cinder"]["backup"]["DRIVER"] = config.cinder.cinder_backup_params.backup_driver

            if config.cinder.cinder_backup_params.backup_driver == "posix":
                config_dict["cinder"]["backup"]["drivers"]["posix"]["BACKUP_PATH"] = "/var/lib/cinder/backups"
                
                config_dict["cinder"]["backup"]["drivers"].pop("nfs", None)
            elif config.cinder.cinder_backup_params.backup_driver == "nfs":
                config_dict["cinder"]["backup"]["drivers"]["nfs"]["NFS_SHARE"] = f"{mgmt_ip}:/export/cinder-backups"
                config_dict["cinder"]["backup"]["drivers"]["nfs"]["MOUNT_POINT_BASE"] = "/var/lib/cinder/cinder/backup" 

                config_dict["cinder"]["backup"]["drivers"].pop("posix", None)

            config_dict["cinder"]["backup"]["COMPRESSION_ALGORITHM"] = config.cinder.cinder_backup_params.compression_algorithm

            config_dict["cinder"]["backup"]["BACKUP_FILE_SIZE"] = config.cinder.cinder_backup_params.backup_file_size_in_bytes
            config_dict["cinder"]["backup"]["BACKUP_SHA_BLOCK_SIZE_BYTES"] = config.cinder.cinder_backup_params.backup_sha_block_size_in_bytes

            config_dict["cinder"]["backup"]["BACKUP_WORKERS"] = config.cinder.cinder_backup_params.backup_workers
        else:
            config_dict["cinder"]["ENABLE_CINDER_BACKUP"] = "no"
            config_dict["cinder"].pop("backup", None)
        
        if "lvm" in config.cinder.enabled_backends:

            config_dict["cinder"]["ENABLED_BACKENDS"].append("lvm-1")

            lvm_config = {
                "DRIVER": "lvm",
                "BACKEND_NAME": "lvm",
                "VOLUME_TYPE_NAME": "iscsi",
                "storage": {
                    "PHYSICAL_VOLUME": config.cinder.physical_volume or "",
                    "VOLUME_GROUP": config.cinder.lvm_vg,
                },
                "TARGET_IP_ADDRESS": mgmt_ip,
                "VOLUME_CLEAR": "zero",
                "VOLUME_CLEAR_SIZE": 1,
            }

            if not config.cinder.physical_volume or not config.cinder.physical_volume.strip():
                lvm_config["storage"]["loopback"] = {
                    "CINDER_VOLUME_LVM_PHYSICAL_PV_LOOP_PATH": str(cinder_loop),
                    "CINDER_VOLUME_LVM_IMAGE_FILE_PATH": "/var/lib/cinder/cinder-volumes.img",
                    "CINDER_VOLUME_LVM_IMAGE_SIZE_IN_GB": str(config.cinder.lvm_image_size_in_gb),
                }
            else:
                lvm_config["storage"]["PHYSICAL_VOLUME"] = config.cinder.physical_volume

            config_dict["cinder"]["backends"]["lvm-1"] = lvm_config

        if "nfs" in config.cinder.enabled_backends:
            config_dict["cinder"]["ENABLED_BACKENDS"].append("nfs-1")

            config_dict["cinder"]["backends"]["nfs-1"] = {
                "DRIVER": "nfs",
                "BACKEND_NAME": "nfs-1",
                "VOLUME_TYPE_NAME": "nfs",
                "USE_EXTERNAL_SHARE": "no",
                "NFS_SHARE": f"{mgmt_ip}:/export/cinder-volumes",
                "MOUNT_POINT_BASE": "/var/lib/cinder/mnt",
                "NFS_SPARSED_VOLUMES": "sparse",
                "ENABLE_SNAPSHOTS": config.cinder.nfs_snapshots_enabled
            }

            config_dict["cinder"]["backends"]["nfs-1"]["ratios"] = {
                "NFS_USED_RATIO": 0.95,
                "NFS_OVERSUB_RATIO": 1.0,
            }
    else:
        config_dict.pop("cinder", {})

    if config.install_manila:

        share_helpers = []
        shares = []

        service_networks = []

        config_dict["manila"]["CREATE_SHARES"] = "yes"
        config_dict["manila"]["BACKEND"] = config.manila.backend
        config_dict["manila"]["SHARE_PROTOCOLS"] = [
            protocol.upper() for protocol in config.manila.share_protocols
        ]

        for protocol in config.manila.share_protocols:
            if protocol.lower() == "nfs":
                share_helpers.append({
                    "NFS": {
                        "name": "manila.share.drivers.helpers.NFSHelper"
                    }
                })

                if config.manila.backend.lower() == "generic":

                    shares.append({
                        "name": "default_nfs_internal_share",
                        "share_protocol": "NFS",
                        "share_size": 1,
                        "share_type": "default_share_type",
                        "is_public": "no",
                        "share_network": "manila_internal_service_network",
                        "access_rules": [
                            {
                                "access": "10.0.0.0/24",
                                "level": "rw",
                                "type": "ip",
                            },
                            {
                                "access": network,
                                "level": "rw",
                                "type": "ip",
                            },
                            {
                                "access": "10.254.0.0/28",
                                "level": "rw",
                                "type": "ip",
                            },
                        ]})

                    shares.append({
                        "name": "default_nfs_public_share",
                        "share_protocol": "NFS",
                        "share_size": 1,
                        "share_type": "default_share_type",
                        "is_public": "no",
                        "share_network": "manila_public_service_network",
                        "access_rules": [
                            {
                                "access": "10.0.0.0/24",
                                "level": "rw",
                                "type": "ip",
                            },
                            {
                                "access": network,
                                "level": "rw",
                                "type": "ip",
                            },
                            {
                                "access": "10.254.0.0/28",
                                "level": "rw",
                                "type": "ip",
                            },
                        ],
                    })

                elif config.manila.backend.lower() == "lvm":
                     shares.append({
                        "name": "default_nfs_share",
                        "share_protocol": "NFS",
                        "share_size": 1,
                        "share_type": "default_share_type",
                        "is_public": "no",
                        "access_rules": [
                            {
                                "access": "10.0.0.0/24",
                                "level": "rw",
                                "type": "ip",
                            },
                            {
                                "access": "172.20.10.0/24",
                                "level": "rw",
                                "type": "ip",
                            },
                        ]})

            elif protocol.lower() == "cifs":
                share_helpers.append({
                    "CIFS": {
                        "name": "manila.share.drivers.helpers.NASHelper"
                    }
                })

                if config.manila.backend.lower() == "generic":

                    service_networks.append([
                        {
                            "name": "manila_internal_service_network",
                            "neutron_network": "internal",
                        },
                        {
                            "name": "manila_public_service_network",
                            "neutron_network": "public",
                        }
                    ])
                     
                    shares.append({
                        "name": "default_cifs_internal_share",
                        "share_protocol": "CIFS",
                        "share_size": 1,
                        "share_type": "default_share_type",
                        "is_public": "no",
                        "share_network": "manila_internal_service_network",
                        "access_rules": [
                            {
                                "access": "10.0.0.0/24",
                                "level": "rw",
                                "type": "ip",
                            },
                            {
                                "access": network,
                                "level": "rw",
                                "type": "ip",
                            },
                            {
                                "access": "10.254.0.0/28",
                                "level": "rw",
                                "type": "ip",
                            },
                        ]})

                    shares.append({
                        "name": "default_cifs_public_share",
                        "share_protocol": "CIFS",
                        "share_size": 1,
                        "share_type": "default_share_type",
                        "is_public": "no",
                        "share_network": "manila_public_service_network",
                        "access_rules": [
                            {
                                "access": "10.0.0.0/24",
                                "level": "rw",
                                "type": "ip",
                            },
                            {
                                "access": network,
                                "level": "rw",
                                "type": "ip",
                            },
                            {
                                "access": "10.254.0.0/28",
                                "level": "rw",
                                "type": "ip",
                            },
                        ],
                    })

                elif config.manila.backend.lower() == "lvm":
                    shares.append({
                        "name": "default_cifs_share",
                        "share_protocol": "CIFS",
                        "share_size": 1,
                        "share_type": "default_share_type",
                        "is_public": "no",
                        "access_rules": [
                            {
                                "access": "samba-user",
                                "level": "rw",
                                "type": "user",
                            },
                        ],
                    })

        config_dict["manila"]["SHARE_HELPERS"] = share_helpers
        config_dict["manila"]["shares"] = shares

        if config.manila.backend.lower() == "generic":

            config_dict["manila"]["backends"]["generic"].pop("SERVICE_IMAGE_AUTHENTICATION", {})

            if config.manila.dhss_auth_type == "password":
                config_dict["manila"]["backends"]["generic"]["SERVICE_IMAGE_AUTHENTICATION"] = ({
                    "SERVICE_INSTANCE_USER": "manila",
                    "SERVICE_INSTANCE_PASSWORD": "manila",
                    "AUTH_METHOD": "password"
                })
            elif config.manila.dhss_auth_type == "ssh_key":
                config_dict["manila"]["backends"]["generic"]["SERVICE_IMAGE_AUTHENTICATION"] = ({
                    "SERVICE_INSTANCE_PRIVATE_KEY": "/etc/manila/ssh/id_manila",
                    "SERVICE_INSTANCE_PUBLIC_KEY": "/etc/manila/ssh/id_manila.pub",
                    "AUTH_METHOD": "ssh_key"
                })

            config_dict["manila"]["share_types"] = [{
                        "name": "default_share_type",
                        "is_public": "yes",
                        "extra_specs": [{
                                "driver_handles_share_servers": "yes"
                        }]
                }]

            config_dict["manila"]["backends"].pop("lvm", None)
        elif config.manila.backend.lower() == "lvm":
            config_dict["manila"]["share_types"] = [{
                                    "name": "default_share_type",
                                    "is_public": "yes",
                                    "extra_specs": [{
                                            "driver_handles_share_servers": "no"
                                    }]
                            }]

            config_dict["manila"]["backends"]["lvm"].update({
                "SHARE_EXPORT_IP": "172.20.10.10",   
                })

            config_dict["manila"]["backends"]["lvm"]["SHARE_TENANT_NETWORK_CIDR"] = "10.0.0.0/24"

            for protocol in config.manila.share_protocols:
                if protocol.lower() in "cifs":
                    config_dict["manila"]["backends"]["lvm"].setdefault("samba", {})
                    config_dict["manila"]["backends"]["lvm"]["samba"]["SAMBA_SERVER_USER"] = "samba-user"
                    config_dict["manila"]["backends"]["lvm"]["samba"]["SAMBA_SERVER_USER_PASSWORD"] = generate_password()
                else:
                    config_dict["manila"]["backends"]["lvm"].pop("samba", None)

            config_dict["manila"]["backends"]["lvm"]["storage"]["SHARE_VOLUME_GROUP"] = config.manila.lvm_vg
            
            if not config.manila.lvm_physical_volume:
                config_dict["manila"]["backends"]["lvm"]["storage"]["loopback"].update({
                    "MANILA_LVM_IMAGE_FILE_PATH": "/var/lib/manila/images/manila-shares.img",
                    "MANILA_LVM_IMAGE_SIZE_IN_GB": str(config.manila.lvm_image_size_in_gb),
                    "MANILA_LVM_LOOP_PATH": str(manila_loop),
                })

            else:
                config_dict["manila"]["backends"]["lvm"]["storage"]["PHYSICAL_VOLUME"] = config.manila.lvm_physical_volume

                for key in (
                    "MANILA_LVM_IMAGE_FILE_PATH",
                    "MANILA_LVM_IMAGE_SIZE_IN_GB",
                    "MANILA_LVM_LOOP_PATH",
                ):
                    config_dict["manila"]["backends"]["lvm"]["storage"].pop(key, None)


            config_dict["manila"]["backends"].pop("generic", None)
    else:
        config_dict.pop("manila", None)

    if config.install_heat:
        config_dict.setdefault("heat", {})

        config_dict["heat"]["INSTALL_DASHBOARD"] = (
            "yes" if config.heat.install_dashboard else "no"
        )

        config_dict["heat"]["API_PORT"] = config.heat.api_port
        config_dict["heat"]["CFN_API_PORT"] = config.heat.cfn_api_port
        config_dict["heat"]["ENGINE_WORKERS"] = config.heat.engine_workers

        config_dict["heat"]["STACK_DOMAIN_NAME"] = config.heat.stack_domain_name
        config_dict["heat"]["STACK_DOMAIN_ADMIN"] = config.heat.stack_domain_admin
        config_dict["heat"]["STACK_DOMAIN_ADMIN_PASSWORD"] = generate_password()

        config_dict["heat"]["STACK_OWNER_ROLE"] = config.heat.stack_owner_role
        config_dict["heat"]["STACK_USER_ROLE"] = config.heat.stack_user_role
    else:
        config_dict.pop("heat", None)

    # Compute
    config_dict.setdefault("compute", {})
    config_dict["compute"]["NOVA_COMPUTE_VIRT_TYPE"] = virt_type
    config_dict["compute"]["CPU_ALLOCATION_RATIO"] = str(config.nova_compute.cpu_allocation_ratio)
    config_dict["compute"]["RAM_ALLOCATION_RATIO"] = str(config.nova_compute.ram_allocation_ratio)
    config_dict["compute"]["DISK_ALLOCATION_RATIO"] = str(config.nova_compute.disk_allocation_ratio)
    config_dict["compute"]["ALLOW_RESIZE_TO_SAME_HOST"] = str(config.nova_compute.allow_resize_to_same_host)

    # OpenStack
    config_dict.setdefault("openstack", {})
    config_dict["openstack"]["OPENSTACK_RELEASE"] = config.os_release.lower()
    config_dict["openstack"].setdefault("REGION_NAME", "RegionOne")

    with open(config_file_path, "w") as f:
        yaml.dump(_remove_empty(config_dict), f, default_flow_style=False, allow_unicode=True, sort_keys=False)

    