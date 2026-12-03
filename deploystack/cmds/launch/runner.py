import subprocess
import os
import sys
import time
import uuid
import shutil
import json
import ipaddress

from passlib.hash import sha512_crypt

from ...utils.config.helpers import prohibited_pw_chars

from ...utils.core import colors
from ...templates import CLOUD_CONFIG_LINUX, CLOUD_CONFIG_LINUX_NO_ROOT, CLOUD_CONFIG_WINDOWS

from ...utils.core.system_utils import is_debian, build_openstack_env_from_file

from ..shell import _run, _os, _os_value, logger

from ...utils.tasks.check_deployment import internal_admin_openrc_file

CIRROS_IMAGE_CHECKSUM = "87617e24a5e30cb3b87fda8c0764838f"

SSH_KEY_PATH = os.path.expanduser("~/.ssh/")
DEFAULT_FLAVOR  = "m1.tiny"
DEFAULT_IMAGE   = "cirros"
DEFAULT_NETWORK = "internal"
EXTERNAL_NET    = "public"

def _is_private_tenant_network(network_id: str) -> bool:
    result = _os("network", "show", network_id, "-f", "json")
    net = json.loads(result.stdout)

    if net.get("router:external", False):
        return False

    subnets = net.get("subnets", [])

    for subnet_id in subnets:
        s = json.loads(_os("subnet", "show", subnet_id, "-f", "json").stdout)
        cidr = s.get("cidr")

        if not cidr:
            continue

        if not ipaddress.ip_network(cidr).is_private:
            return False

    return True

def _get_router_and_provider_network(tenant_network_name: str, env) -> tuple[str | None, str | None]:
    networks = json.loads(_os("network", "list", "--name", tenant_network_name, "-f", "json", "-c", "ID").stdout)
    if not networks:
        return None, None

    network_id = networks[0]["ID"]
    subnets = json.loads(_os("subnet", "list", "--network", network_id, "-f", "json", "-c", "ID").stdout)
    subnet_ids = {subnet["ID"] for subnet in subnets}

    routers = json.loads(_os("router", "list", "-f", "json", env=env).stdout)

    for router in routers:
        router_info = json.loads(_os("router", "show", router["ID"], "-f", "json", env=env).stdout)
        if any(interface.get("subnet_id") in subnet_ids for interface in router_info.get("interfaces_info", [])):
            gateway = router_info.get("external_gateway_info")
            if gateway:
                return router_info["name"], gateway["network_id"]

    return None, None

def _get_router_for_external_network(network_id: str) -> str:

    routers = json.loads(_os("router", "list", "--long", "-f", "json", "-c", "Name", "-c", "network_id", "-c", "External gateway info").stdout)

    for router in routers:
        router_name = router["Name"]
        gateway = router["External gateway info"]

        if not gateway:
            continue

        net_id = gateway["network_id"]

        if net_id == network_id:
            return router_name

    return None

def _is_local_network_type_by_id(network_id: str) -> bool:
    network = json.loads(_os("network", "show", network_id, "-f", "json").stdout)

    return network.get("provider:network_type") == "local"

def _is_external_network_by_id(network_id: str) -> bool:
    net = json.loads(_os("network", "show", network_id, "-f", "json").stdout)
    return net.get("router:external", False)

def _get_external_network(preferred: str | None = None) -> str:

    out = _os("network", "list", "-f", "json")
    networks = json.loads(out.stdout)

    if preferred:
        for net in networks:
            if preferred.lower() in net["Name"].lower() or net["Name"].lower() in preferred.lower():
                if _is_external_network_by_id(net["ID"]):
                    return net["ID"]

    external_nets = [n for n in networks if _is_external_network_by_id(n["ID"])]

    if not external_nets:
        logger.error(f"{colors.RED}No external network (router:external=True) found in the project/cloud.{colors.RESET}")
        sys.exit(1)

    return external_nets[0]["ID"]

def _ensure_keypair(key_path: str = SSH_KEY_PATH, name: str = None) -> str:

    keypair_name = f"{name}-keypair"

    if not os.path.isfile(key_path):
        print(f"Creating local '{keypair_name}' ssh key at {key_path}")

        subprocess.run(["ssh-keygen", "-t", "rsa", "-b", "2048", "-N", "", "-f", key_path], check=True, stdout=subprocess.DEVNULL)
    else:
        print(f"SSH key already exists: {key_path}")

    pub_key_path = key_path + ".pub"

    existing = _os("keypair", "list", "-f", "value", "-c", "Name")
    if keypair_name not in existing.stdout.splitlines():
        print(f"Registering keypair '{keypair_name}' in OpenStack ...\n")
        _os("keypair", "create", "--public-key", pub_key_path, keypair_name)
    else:
        print(f"Keypair '{keypair_name}' already exists in OpenStack\n")

    return keypair_name

def _get_cirros_image_checksum(image_name="cirros") -> str | None:
    try:
        out = _os("image", "show", image_name, "-f", "value", "-c", "checksum")
        return out.stdout.strip()
    except Exception:
        logger.error(f"{colors.RED}Unable to find checksum for CirrOS image{colors.RESET}")
        sys.exit(1)

def _get_flavor_root_disk_size(flavor_name_or_id: str) -> int:

    try:
        out = _os("flavor", "show", flavor_name_or_id, "-f", "value", "-c", "disk")
        return int(out.stdout.strip())
    except Exception:
        logger.error(f"{colors.RED}Unable to find root disk size of '{flavor_name_or_id}' flavor{colors.RESET}")
        sys.exit(1)

def _get_image_properties(image_id: str) -> dict:

    out = _os("image", "show", image_id, "-f", "json")
    data = json.loads(out.stdout)
    props = data.get("properties") or {}

    return {
        "name":         data.get("name"),
        "os_distro":    props.get("os_distro", "").lower(),
        "os_type":      props.get("os_type", "").lower(),
        "os_version":   props.get("os_version"),
        "os_admin_user": props.get("os_admin_user")
    }

def _get_default_image(preferred: str) -> str:
    out = _os("image", "list", "--status", "active", "-f", "value", "-c", "ID", "-c", "Name")
    for line in out.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        image_id, image_name = parts
        if preferred.lower() == image_name.lower():

            return image_id

    logger.error(f"{colors.RED}No active image found with name '{preferred}'{colors.RESET}")
    sys.exit(1)

def _get_default_flavor(preferred: str = DEFAULT_FLAVOR) -> str:
    out = _os("flavor", "list", "-f", "value", "-c", "ID", "-c", "Name")
    for line in out.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and preferred.lower() in parts[1].lower():
            return parts[0]
        
    lines = out.stdout.splitlines()
    return lines[0].split()[0] if lines else "1"

def _delete_error_instance(instance_id: str):
    try:
        subprocess.run(["openstack", "server", "delete", instance_id], check=True)
    except subprocess.CalledProcessError as e:
        print(f"Error when deleting instance {instance_id}: {e}")

def _internal_router_has_gateway(router_name: str, env=None) -> bool:

    field_name: str

    if is_debian():
        field_name = "external_gateways"
    else:
        field_name = "external_gateway_info"

    result = _run(["openstack", "router", "show", router_name, "-f", "json", "-c", field_name], env=env)
    external_gateways = json.loads(result.stdout)

    gateways = external_gateways.get(field_name, [])
    return bool(gateways)

def _get_instance_ip(instance_name: str, network_name: str) -> str:
    result = _run(["openstack", "server", "list", "-f", "json"])
    servers = json.loads(result.stdout)
    
    for s in servers:
        if s["Name"] == instance_name:
            return s["Networks"].get(network_name, [None])[0]
    return None

def _get_default_network(preferred: str | None = None) -> str:
    out = _os("network", "list", "-f", "value", "-c", "ID", "-c", "Name")
    lines = [line.split(None, 1) for line in out.stdout.splitlines() if line.strip()]

    if preferred:
        for net_id, net_name in lines:
            if preferred.lower() == net_name.lower():
                return net_id
        logger.error(f"Network '{preferred}' not found.")
        sys.exit(1)

    for net_id, net_name in lines:
        if "internal" in net_name.lower() and not _is_external_network_by_id(net_id):
            return net_id

    for net_id, net_name in lines:
        if not _is_external_network_by_id(net_id) and "public" not in net_name.lower():
            return net_id

    logger.error("No suitable internal network found. Cannot use public network by default.")
    sys.exit(1)

def _get_server_id(name: str) -> str:

    out = _os("server", "list", "--name", f"^{name}$", "-f", "value", "-c", "ID", "-c", "Name")

    matches = [line.split(None, 1) for line in out.stdout.splitlines() if line.strip()]

    exact = [srv_id for srv_id, srv_name in matches if srv_name.strip() == name]

    if not exact:
        logger.error(f"No server found with name '{name}'")
        sys.exit(1)
    if len(exact) > 1:
        logger.error(
            f"Multiple servers found with name '{name}': {exact}\n"
            f"Use a unique name or pass the server ID directly."
        )
        sys.exit(1)
    return exact[0]

def _get_floating_ip_id(fip_address: str) -> str:

    out = _os("floating", "ip", "list", "--floating-ip-address", fip_address,  "-f", "value", "-c", "ID")

    fip_id = out.stdout.strip().splitlines()[0] if out.stdout.strip() else ""
    if not fip_id:
        logger.error(f"Floating IP {fip_address} not found")
        sys.exit(1)
    return fip_id

def _generate_user_config(ostype: str, default_user: str, password: str, public_key: str = None) -> str:

    if ostype == "linux":
        template_path = (
            CLOUD_CONFIG_LINUX_NO_ROOT
            if default_user != "root"
            else CLOUD_CONFIG_LINUX
        )
    else:
        template_path = CLOUD_CONFIG_WINDOWS

    if ostype == "linux":

        password_hash = sha512_crypt.hash(password)

        with open(template_path, "r") as f:
            template = f.read()
            linux_config_drive = template.format(
                default_user=default_user,
                password_hash=password_hash,
                public_key=public_key,
            )
    elif ostype == "windows":
        with open(template_path, "r") as f:
            template = f.read()
            windows_config_drive = template.format(
                password=password,
                public_key=public_key,
                default_user=default_user
            )

    code = uuid.uuid4().hex
    base_path = f"/tmp/config_drive_{code}"
    openstack_path = os.path.join(base_path, "openstack", "latest")
    os.makedirs(openstack_path, exist_ok=True)

    ostype = (ostype or "").lower()

    if ostype == "windows":
        content = windows_config_drive
    elif ostype == "linux":
        content = linux_config_drive

    file_path = os.path.join(openstack_path, "user_data")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)

    return file_path

def _create_server(name: str, image_id: str, flavor_id: str,
                  network_id: str, keypair_name: str, boot_from_volume: bool, volume_size_in_gb: int, keep_volume: bool) -> str:
    """Create server and return its ID."""

    server_id: str = None

    print(f"Launching instance '{name}' ...\n")

    try:

        create_server_cmd = [
            "openstack", "server", "create",
            "--image",    image_id,
            "--flavor",   flavor_id,
            "--network",  network_id,
            "--key-name", keypair_name,
        ]

        if boot_from_volume:
            if volume_size_in_gb is not None:
                create_server_cmd.extend(["--boot-from-volume", str(volume_size_in_gb)])

                if not keep_volume:
                    create_server_cmd.append("--delete-on-termination")

        create_server_cmd.extend(["-f", "value", "-c", "id", name])

        result = _run(create_server_cmd)

        server_id = result.stdout.strip()
        if not server_id:
            logger.error("Server creation failed:\n" + result.stderr)
            sys.exit(1)

        return server_id
    
    except subprocess.CalledProcessError as e:

        out = subprocess.run(["openstack", "server", "list", "--long", "--status",  "ERROR",  "-f", "value", "-c", "ID", "-c", "Name"], capture_output=True, text=True, check=True)

        for line in out.stdout.splitlines():
            instance_id, instance_name = line.split(None, 1)
            if name in instance_name:
                _delete_error_instance(instance_id)

        logger.error(
            f"{colors.RED}"
            f"OpenStack server creation failed: {e.stderr}"
            f"{colors.RESET}\n\n"
            f"For more information about the error, please see the log: "
            f"/var/log/nova/nova-compute.log"
        )
        
        sys.exit(1) 

def _create_server_with_password(
    name: str,
    image_id: str,
    flavor_id: str,
    network_id: str,
    keypair_name: str,
    os_type: str,
    username: str,
    password: str,
    boot_from_volume: bool,
    volume_size_in_gb: int, 
    keep_volume: bool,
    public_key: str = None,
) -> str:
    """Create server with cloud-init user config and return its ID."""

    config_drive_file_path = _generate_user_config(os_type, username, password, public_key)

    server_id: str = None

    print(f"Launching instance '{name}' ...\n")

    try:
        create_server_cmd = [
            "openstack", "server", "create",
            "--image",        image_id,
            "--flavor",       flavor_id,
            "--network",      network_id,
            "--key-name",     keypair_name,
            "--config-drive", "true",
            "--user-data",    config_drive_file_path]

        if boot_from_volume:
            if volume_size_in_gb is not None:
                create_server_cmd.extend(["--boot-from-volume", str(volume_size_in_gb)])

                if not keep_volume:
                    create_server_cmd.append("--delete-on-termination")
        
        create_server_cmd.extend(["-f", "value", "-c", "id", name])

        result = _run(create_server_cmd)

        server_id = result.stdout.strip()
        if not server_id:
            logger.error(f"{colors.RED}Server creation failed:\n{result.stderr}{colors.RESET}")
            sys.exit(1)
        return server_id
    
    except subprocess.CalledProcessError as e:
        out = subprocess.run(["openstack", "server", "list", "--long", "--status",  "ERROR",  "-f", "value", "-c", "ID", "-c", "Name"], capture_output=True, text=True, check=True)

        for line in out.stdout.splitlines():
            instance_id, instance_name = line.split(None, 1)
            if name in instance_name:
                _delete_error_instance(instance_id)

        logger.error(
            f"{colors.RED}"
            f"OpenStack server creation failed: {e.stderr}"
            f"{colors.RESET}\n\n"
            f"For more information about the error, please see the log: "
            f"/var/log/nova/nova-compute.log"
        )
        sys.exit(1) 

    finally:
        if os.path.exists(config_drive_file_path):
            base_dir = os.path.dirname(
                os.path.dirname(
                    os.path.dirname(config_drive_file_path)
                )
            )
            shutil.rmtree(base_dir, ignore_errors=True)

def _allocate_floating_ip(external_net: str = EXTERNAL_NET) -> str:
    """Allocate a floating IP and return its address."""
    print("Allocating floating IP ...")
    fip = _os_value("floating", "ip", "create", "-c", "floating_ip_address", external_net)
    if not fip:
        logger.error(f"{colors.RED}Unable to allocate floating IP{colors.RESET}")
        sys.exit(1)
    return fip

def _attach_floating_ip(server_id: str, fip: str) -> None:
    print(f"Attaching floating IP {fip} to instance {server_id} ...\n")
    _os("server", "add", "floating", "ip", server_id, fip)

def _wait_for_active(server_id: str, timeout: int = 100):

    deadline = time.time() + timeout

    while time.time() < deadline:

        status = _os_value("server", "show", server_id, "-f", "value", "-c", "status").strip().upper()

        if status == "ACTIVE":
            return

        if status == "ERROR":
            logger.error(f"{colors.RED}Server {server_id} is in ERROR state{colors.RESET}\n")

            out = subprocess.run(["openstack", "server", "list", "--status", "ERROR", "-f", "value", "-c", "ID"], capture_output=True, text=True,check=True)

            error_ids = out.stdout.splitlines()

            for instance_id in error_ids:
                if instance_id == server_id:
                    _delete_error_instance(instance_id)

            sys.exit(1)

        time.sleep(5)

    logger.error(
        f"{colors.RED}Timeout exceeded ({timeout}s). "
        f"Server {server_id} did not become ACTIVE.{colors.RESET}\n"
    )
    sys.exit(1)

def _print_summary(name: str, fip: str, key_path: str | None, is_password: bool,
                  username: str, password: str, os_type: str, ip_address: str = None, show_access: bool = True) -> None:

    os_type = (os_type or "").lower()
    ip = fip or ip_address

    print(f"{colors.GREEN}Instance '{name}' successfully started{colors.RESET}\n")

    if not show_access:
        print(
            "Access is only available via internal/local network.\n"
            "No external SSH or Floating IP is configured for this instance.\n"
        )
        return

    if fip:
        print(f"Attached Floating IP : {fip}\n")

    if os_type == "linux":
        ssh_target = ip

        if key_path:
            ssh_cmd = f"ssh -i {key_path} {username}@{ssh_target}"
            print(f"You can connect to the instance with:\n  {ssh_cmd}\n")
        else:
            ssh_cmd = f"ssh {username}@{ssh_target}"
            print(f"You can connect to the instance with:\n  {ssh_cmd}\n")

            logger.info(f"{colors.YELLOW}Specify your private key with -i if password auth is disabled.{colors.RESET}\n")

    elif os_type == "windows":
        print(f"You can connect via RDP to: {ip}\n")

        logger.warning(
            f"{colors.YELLOW}Ensure that a security group rule is configured "
            f"to allow inbound TCP port 3389 (RDP) from your public IP or network."
            f"{colors.RESET}\n"
        )

    if is_password:
            print(
                f"You can log in with credentials:\n"
                f"  username: {username}\n"
                f"  password: {password}"
            )

def launch(
    name: str           = "cirros-instance",
    image: str          = DEFAULT_IMAGE,
    flavor: str         = DEFAULT_FLAVOR,
    network: str        = DEFAULT_NETWORK,
    keypair: str        = "",
    key_path: str       = SSH_KEY_PATH,
    external_net: str   = EXTERNAL_NET,
    password: str       = "",
    timeout: int        = 100,
    boot_from_volume: bool = False,
    volume_size_in_gb: int = 0,
    keep_volume_on_termination: bool = False,
) -> None:

    os.makedirs(SSH_KEY_PATH, exist_ok=True)
    key_path = os.path.join(SSH_KEY_PATH, f"id_{name}")

    image_id   = _get_default_image(image)
    flavor_id  = _get_default_flavor(flavor)
    network_id = _get_default_network(network)
    is_private = _is_private_tenant_network(network_id)
    is_local_network = _is_local_network_type_by_id(network_id)

    props = _get_image_properties(image_id) or {}

    os_type      = (props.get("os_type") or "").lower()
    os_distro    = (props.get("os_distro") or "").lower()
    image_name   = (props.get("name") or "").lower()
    os_admin_user = (props.get("os_admin_user") or "")

    external_net_id = _get_external_network(external_net if external_net != EXTERNAL_NET else None)

    provider_network_id = None
    external_router_name = None

    password_enabled = True
    show_access = True

    fip: str = None
    instance_ip_address: str = None

    volume_size: int = None

    admin_internal_env = build_openstack_env_from_file(internal_admin_openrc_file)

    if _is_external_network_by_id(network_id):
        external_router_name = _get_router_for_external_network(external_net_id)
    else:
        external_router_name, provider_network_id = _get_router_and_provider_network(network, admin_internal_env)

    if " " in password:
        logger.error(f"{colors.RED}Cloud-init password invalid: contains spaces{colors.RESET}")
        sys.exit(1)
    elif any(c in password for c in prohibited_pw_chars):
        logger.error(f"{colors.RED}Cloud-init password invalid: illegal characters{colors.RESET}")
        sys.exit(1)

    if boot_from_volume:
        flavor_disk_size = _get_flavor_root_disk_size(flavor_id)

        if volume_size_in_gb is not None:
            if volume_size_in_gb < flavor_disk_size:
                logger.error(f"{colors.RED}ERROR: The specified root volume size ({volume_size_in_gb} GB) is smaller than the flavor's root disk size ({flavor_disk_size} GB).{colors.RESET}")
                sys.exit(1)

        volume_size = volume_size_in_gb or flavor_disk_size

    if not keypair:
        key_path = key_path or os.path.join(SSH_KEY_PATH, f"id_{name}")
        keypair = _ensure_keypair(key_path, name)
        with open(f"{key_path}.pub", "r") as f:
            public_key = f.read().strip()
    else:
        key_path = None
        public_key = None

    if "cirros" in image_name and _get_cirros_image_checksum() is not None and _get_cirros_image_checksum() == CIRROS_IMAGE_CHECKSUM and password not in (None, ""):
        password_enabled = False
        logger.info(f"{colors.YELLOW}CirrOS detected. Skipping password configuration (unsupported image).{colors.RESET}\n")

    elif (not os_type or not os_distro) and password not in (None, ""):
        password_enabled = False
        logger.warning(f"{colors.YELLOW}Missing image metadata. Skipping password configuration for safety.{colors.RESET}\n")

    elif os_type not in ("windows", "linux") and password not in (None, ""):
        password_enabled = False
        logger.warning(
        f"{colors.YELLOW}Invalid ostype '{os_type}' specified. "
        f"Valid values are 'windows' or 'linux'. "
        f"No config drive will be created for this VM.{colors.RESET}\n"
    )

    if password_enabled and password:
        server_id = _create_server_with_password(name=name, image_id=image_id, flavor_id=flavor_id, network_id=network_id, keypair_name=keypair, os_type=os_type, username=os_admin_user, 
                                                 password=password, public_key=public_key, boot_from_volume=boot_from_volume, volume_size_in_gb=volume_size, keep_volume=keep_volume_on_termination)
    else:
        server_id = _create_server(name=name, image_id=image_id, flavor_id=flavor_id, network_id=network_id, 
                                   keypair_name=keypair, boot_from_volume=boot_from_volume, volume_size_in_gb=volume_size, keep_volume=keep_volume_on_termination)

    _wait_for_active(server_id, timeout)

    if is_private:

        if not external_router_name:
            logger.warning(f"{colors.YELLOW}No router with external gateway found for tenant network '{network}'.{colors.RESET}\n")

            instance_ip_address = _get_instance_ip(name, network)

        elif _internal_router_has_gateway(router_name=external_router_name, env=admin_internal_env) and not is_local_network:

            fip = _allocate_floating_ip(provider_network_id or network)

            _attach_floating_ip(server_id, fip)

            instance_ip_address = fip

        else:
            instance_ip_address = _get_instance_ip(name, network)

            if not _internal_router_has_gateway():
                logger.warning(
                    f"{colors.YELLOW}"
                    "The internal router is not connected to an external gateway. "
                    "Floating IP allocation will be skipped and the instance will "
                    f"be reachable only through the '{network}' network."
                    f"{colors.RESET}\n"
                )
            elif is_local_network:
                logger.warning(
                    f"{colors.YELLOW}"
                    f"The '{network_id}' network is a local provider network. "
                    "It is intended for testing only and does not provide external connectivity. "
                    "Floating IP allocation will be skipped."
                    f"{colors.RESET}\n"
                )
    else:
        instance_ip_address = _get_instance_ip(name, network)

    if is_local_network:
        instance_ip_address = None
        fip = None
        show_access = False
    
    if password_enabled and password:
        _print_summary(name, fip, key_path, True, os_admin_user, password, os_type, instance_ip_address, show_access)
    elif "cirros" in image_name and _get_cirros_image_checksum() is not None and _get_cirros_image_checksum() == CIRROS_IMAGE_CHECKSUM:
        _print_summary(name, fip, key_path, False, "cirros", None, "linux", instance_ip_address, show_access)
    else:
        _print_summary(name, fip, key_path, False, os_admin_user, None, os_type, instance_ip_address, show_access)