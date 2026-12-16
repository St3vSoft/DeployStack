
import os
import time
import subprocess

from pathlib import Path

from ....utils.core.system_utils import is_module_loaded, kernel_module_exists, is_service_active
from ....utils.core.commands import run_command
from ....utils.core.system_utils import service_exists, is_debian

encap_modules = {
    "vxlan": ["vport_vxlan", "vxlan"],
    "geneve": ["vport_geneve", "geneve"],
}

ifaces_config_exclude_patterns = { "openvswitch", "br-shares" }

OVSDB_SOCKET = "unix:/var/run/openvswitch/db.sock"
POLL_INTERVAL = 5


def check_ovsdb(debug=False):
    try:
        result = subprocess.run(
            ["ovs-vsctl", "show"],
            capture_output=True,
            text=True,
            timeout=3
        )

        if debug and result.returncode != 0:
            print(f"[DEBUG] OVSDB ERROR: {result.stderr.strip()}")

        return result.returncode == 0

    except subprocess.TimeoutExpired:
        if debug:
            print("[DEBUG] OVSDB TIMEOUT (3s)")
        return False

    except FileNotFoundError:
        if debug:
            print("[DEBUG] ovs-vsctl command not found")
        return False


def check_ovs_vswitchd(debug=False):
    try:
        result = subprocess.run(
            ["ovs-appctl", "-t", "ovs-vswitchd", "version"],
            capture_output=True,
            text=True,
            timeout=3
        )

        if debug and result.returncode != 0:
            print(f"[DEBUG] VSWITCHD ERROR: {result.stderr.strip()}")

        return result.returncode == 0

    except subprocess.TimeoutExpired:
        if debug:
            print("[DEBUG] VSWITCHD TIMEOUT (3s)")
        return False

    except FileNotFoundError:
        if debug:
            print("[DEBUG] ovs-appctl command not found")
        return False


def monitor_ovs(retries=10, delay=2, debug=False):

    db_status = False
    vswitchd_status = False

    for attempt in range(1, retries + 1):

        db_status = check_ovsdb(debug)
        vswitchd_status = check_ovs_vswitchd(debug)

        if debug:
            print(
                f"[DEBUG] OVS check {attempt}/{retries} | "
                f"OVSDB={'UP' if db_status else 'DOWN'} | "
                f"VSWITCHD={'UP' if vswitchd_status else 'DOWN'}"
            )

        if db_status and vswitchd_status:
            if debug:
                print("[DEBUG] Open vSwitch HEALTHY")
            return {
                "ovsdb": True,
                "vswitchd": True,
                "healthy": True
            }

        if attempt < retries:
            time.sleep(delay)

    if debug:
        print("[DEBUG] Open vSwitch HEALTH CHECK FAILED")

    return {
        "ovsdb": db_status,
        "vswitchd": vswitchd_status,
        "healthy": False
    }


def wait_ovs_healtly() -> bool:

    print("[DEBUG] Checking Open vSwitch systemd service...")

    service_active = is_service_active("openvswitch-switch.service")

    print(f"[DEBUG] systemd service: {'ACTIVE' if service_active else 'INACTIVE'}")

    if not service_active:
        print()

        if not run_command(
            ["systemctl", "restart", "openvswitch-switch"],
            "Starting OpenvSwitch...",
            retries=5,
            delay=50
        ):
            print("[DEBUG] Open vSwitch restart command FAILED")
            return False

        print()

    print("[DEBUG] Checking Open vSwitch daemons...")

    status = monitor_ovs(debug=True)

    if not status["healthy"]:

        print()
        print("[DEBUG] OVS unhealthy, attempting restart...")
        
        if not run_command(
            ["systemctl", "restart", "openvswitch-switch"],
            "Restarting OpenvSwitch...",
            retries=5,
            delay=50
        ):
            print("[DEBUG] Open vSwitch restart FAILED")
            return False

        print()
        print("[DEBUG] Checking OVS after restart...")

        status = monitor_ovs(debug=True)

        if not status["healthy"]:
            print("[DEBUG] Open vSwitch still unhealthy after restart")
            print(f"[DEBUG] Final status: {status}")
            return False

    print("[DEBUG] Open vSwitch HEALTHY - continuing deployment")

    return True


def restart_ovs_services():
    if service_exists("nova-api.service"):
        if not run_command(["systemctl", "restart", "nova-api"], "Restarting Nova API...", False, None, 3, 5): return False
    
    if service_exists("neutron-server.service"):
        if not run_command(["systemctl", "restart", "neutron-server", "neutron-openvswitch-agent", "neutron-dhcp-agent", "neutron-metadata-agent", "neutron-l3-agent", "nova-compute"], "Restarting Neutron OVS services...", False, None, 3, 5): return False
    elif service_exists("neutron-api.service") and is_debian():
        if not run_command(["systemctl", "restart", "neutron-api", "neutron-rpc-server", "neutron-l3-agent", "neutron-openvswitch-agent", "neutron-metadata-agent", "nova-compute"], "Restarting Neutron services...", False, None, 3, 5): return False  
    else:
        if not run_command(["systemctl", "restart", "neutron-periodic-workers", "neutron-rpc-server", "apache2", "neutron-openvswitch-agent", "neutron-dhcp-agent", "neutron-metadata-agent", "neutron-l3-agent", "nova-compute"], "Restarting Neutron OVS services...", False, None, 3, 5): return False

    return True

def restart_ovn_services():
    
    if service_exists("nova-api.service"):
        if not run_command(["systemctl", "restart", "nova-api"], "Restarting Nova API...", False, None, 3, 5): return False

    if service_exists("neutron-server.service"):
        if not run_command(
            ["systemctl", "restart",
            "neutron-server",
            "neutron-ovn-metadata-agent",
            "nova-compute"],
            "Restarting Neutron and Nova services...", False, None, 3, 5
        ):
            return False
    elif service_exists("neutron-api.service") and is_debian():
        if not run_command(["systemctl", "restart", "neutron-api", "neutron-rpc-server", "neutron-ovn-metadata-agent", "nova-compute"], "Restarting Neutron services...", False, None, 3, 5): return False
    else:
        if not run_command(
            ["systemctl", "restart",
            "neutron-periodic-workers", "apache2",
            "neutron-ovn-metadata-agent",
            "nova-compute"],
            "Restarting Neutron and Nova services...", False, None, 3, 5
        ):
            return False
        
    return True

def enable_kernel_module(module_names: list[str]) -> bool:
    try:
        for module_name in module_names:
            if not is_module_loaded(module_name) and kernel_module_exists(module_name):
                if not run_command(["modprobe", module_name], f"Enabling '{module_name}' kernel module... ") : return False

        return True
    except subprocess.CalledProcessError:
        return False
    except:
        return False

def write_permanent_modules_conf(file_path: str, modules: list[str]):
    modules_file = Path(file_path)
    
    modules_file.parent.mkdir(parents=True, exist_ok=True)
    modules_file.write_text("\n".join(modules) + "\n")

def enable_ipv4_forwarding() -> bool:
    with open("/proc/sys/net/ipv4/ip_forward") as f:
        ip_forward = int(f.read().strip())

    if ip_forward != 1:

        if not run_command(
            ["sysctl", "-w", "net.ipv4.ip_forward=1"],
            "Enabling IPv4 IP Forwarding..."
        ):
            return False
        else:
            print()

    sysctl_file = "/etc/sysctl.d/99-openstack-forwarding.conf"

    if not os.path.exists(sysctl_file):
        with open(sysctl_file, "w") as f:
            f.write("net.ipv4.ip_forward = 1\n")

    return True
