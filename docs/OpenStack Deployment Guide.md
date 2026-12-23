# DeployStack OpenStack Deployment Guide

This guide walks you through deploying OpenStack using **DeployStack**. There are three available paths depending on how much control you want over the configuration.

---

## Prerequisites

### 1. Uninstall `Netplan` and install `ifupdown`

Before starting the deployment, make sure your system uses **ifupdown** for network interface management instead of **Netplan**.

> [!NOTE]
>
> * On Debian 12/13, `ifupdown` is already integrated; skip removal or installation steps.
> * On Ubuntu-based distributions, removing Netplan may be possible on some releases, but it is generally safer to **disable it temporarily** rather than uninstalling it completely.

```bash
# Optional: Remove Netplan (if safe for your distro)
sudo systemctl disable systemd-networkd
sudo apt remove --purge netplan.io -y

# Install ifupdown
sudo apt install ifupdown -y
```
Enable ifupdown at system startup:

```bash
sudo systemctl enable networking
```

**2.** Disable `NetworkManager` and related services

Before proceeding, make sure that `NetworkManager` and all its related services are disabled to prevent conflicts with ifupdown during the OpenStack deployment.

```bash
# Stop and disable NetworkManager
sudo systemctl disable --now NetworkManager.service

# Disable related NetworkManager services, if present
sudo systemctl disable --now NetworkManager-wait-online.service
sudo systemctl disable --now NetworkManager-dispatcher.service
sudo systemctl disable --now systemd-resolved.service
```

Verify that `NetworkManager` is no longer running:

```bash
systemctl is-active NetworkManager
```

The expected output is inactive.

> [!IMPORTANT]
>
> - Network interfaces must be managed exclusively through `ifupdown`.
> - Make sure `networking.service` remains enabled.
> - Do not disable `systemd-networkd` if it is required by your distribution or another network configuration component.
> - If connected remotely via SSH, ensure that the `ifupdown` configuration is ready before disabling `NetworkManager` to avoid losing network connectivity.
---

### 2. Configuring the interfaces with `ifupdown`

Create a new file in `/etc/network/interfaces.d/network` to configure your interface(s) with a basic setup:

```bash
auto lo
iface lo inet loopback

auto <interface-name>
iface <interface-name> inet static
    address <your-ip>
    netmask <your-netmask>
    gateway <your-gateway>
    dns-nameservers <dns-servers> # Example: 8.8.8.8 1.1.1.1
```


> [!WARNING]
> To ensure that `ifupdown` reads and configures network interfaces defined in `/etc/network/interfaces.d/`, make sure the following line is present in the main `/etc/network/interfaces` file:
> ```bash
> source /etc/network/interfaces.d/*
> ```
> Without this directive, interface configuration files stored in `/etc/network/interfaces.d/` may not be loaded automatically.

---

### 3. Restarting `ifupdown`

Before restarting the networking service, flush the IP addresses from all relevant interfaces:

```bash
sudo ip addr flush dev <interface-name>
```

Restart the networking service to apply changes:

```bash
sudo systemctl restart networking
```

> [!TIP]
> If the networking service fails to restart, repeat the flush for each interface or reboot the system to ensure all network settings are applied.

---

## Deployment Paths

### Path 1 — Fully Automatic (Recommended)

The simplest option. The tool auto-detects your network interface, generates a configuration file, and immediately starts deployment:

```bash
deploystack deploy --allinone
```

> [!WARNING]
>  Automatic configuration file generation may not always be accurate. If your system has multiple network interfaces, it is recommended to use `--generate-only` first to review the generated configuration. Verify that `neutron.ovs.PUBLIC_BRIDGE_INTERFACE` or `neutron.ovn.OVN_PUBLIC_BRIDGE_INTERFACE` points to the correct interface, otherwise instances may lack internet access.

---

### Path 2 — Semi-Automatic (Review Before Deploying)

**Step 1 — Generate the configuration:**

```bash
deploystack deploy --allinone --generate-only
```

This creates a pre-compiled file `openstack-config-xxxx.yaml` in the current directory.

**Step 2 — Review and edit the file if needed, then deploy:**

```bash
deploystack deploy --config-file openstack-config-xxxx.yaml
```

> [!WARNING]
> If your system has snap packages installed, review the loop device values in the generated configuration before deploying. See [Loopback device race conditions on storage nodes](https://st3vsoft.github.io/DeployStack/docs/OpenStack%20Deployment%20Guide/#loopback-device-race-conditions-on-storage-nodes).

---

### Path 3 — Fully Manual

**Step 1 — Generate an empty configuration template:**

```bash
deploystack generate-config ~/openstack-config.yaml
```

**Step 2 — Edit the configuration file manually.** Refer to the [Configuration File Reference](https://st3vsoft.github.io/DeployStack/docs/Configuration%20File/) for all parameters.

**Step 3 — Start the deployment:**

```bash
deploystack deploy --config-file ~/openstack-config.yaml
```

> [!WARNING]
> When running DeployStack in VMware, VirtualBox, or KVM, configure `provider_networks` with `type: flat`. VLAN networks require 802.1Q trunk ports on the physical switch.
>
> External connectivity may also require additional gateway MAC handling. DeployStack automatically applies the appropriate correction based on the configured Neutron driver. See [Gateway MAC handling in virtualized environments](https://st3vsoft.github.io/DeployStack/docs/OpenStack%20Deployment%20Guide/#gateway-mac-handling-in-virtualized-environments).
---

## Deployment Completion

When deployment finishes successfully, the tool will print a summary:

```diff
+ *** OpenStack Deployment Completed Successfully! ***

Access your OpenStack services:
 - Horizon Dashboard: http://<HOST_IP>/dashboard
 - Keystone API:      http://<HOST_IP>:5000/

Tip: Use the ADMIN credentials from your config file to log in.
Note: Ensure your firewall allows HTTP/HTTPS access to this host.
Credentials Scripts: /root/admin-openrc.sh and /root/demo-openrc.sh
```

### Accessing OpenStack

* **Horizon Dashboard:** `http://<HOST_IP>/dashboard`

> [!NOTE]
> On Debian, Horizon is available at `http://<IP_ADDRESS>/horizon` due to issues with changing the virtual host.

* **Keystone API:** `http://<HOST_IP>:5000/`

### Credentials Scripts

Two OpenRC scripts are generated in `/root/`:

| File                    | User                    |
| ----------------------- | ----------------------- |
| `/root/admin-openrc.sh` | `admin` — full access   |
| `/root/demo-openrc.sh`  | `demo` — limited access |

Source a script to authenticate your CLI session:

```bash
source /root/admin-openrc.sh
```

Generate a token:

```bash
openstack token issue
```

> [!NOTE]
> Ensure firewall allows HTTP access on port `80` (Horizon) and `5000` (Keystone).

### Network Configuration Backup

DeployStack backs up existing `ifupdown` network configuration files to `/root/net-backup/` to avoid conflicts with OVS bridges:

```bash
ls /root/net-backup/
```

---

## Summary

| Path            | Command                                                      | Use case                                   |
| --------------- | ------------------------------------------------------------ | ------------------------------------------ |
| Fully Automatic | `deploy --allinone`                                          | Fastest setup                              |
| Semi-Automatic  | `deploy --allinone --generate-only` → `deploy --config-file` | Review or tweak settings before deployment |
| Fully Manual    | `generate-config` → edit → `deploy --config-file`            | Full control over parameters               |

---

### Deployment Warnings

We recommend consulting this section to review certain deployment warnings before proceeding.

#### Gateway MAC handling in virtualized environments

When OpenStack is deployed inside a virtual machine, instances may fail to reach external networks even though the host VM itself has working Internet access.

The root cause is typically related to Layer 2 (Ethernet) filtering performed by the underlying hypervisor. Neutron routers use their own MAC addresses on the external network, which differ from the MAC address assigned to the virtual NIC of the VM hosting OpenStack. Some hypervisors, particularly VirtualBox when using bridged adapters or Wi-Fi uplinks, may filter or drop Ethernet frames whose source MAC address differs from the virtual adapter's MAC address.

As a result, ARP requests sent by Neutron routers to resolve the external gateway's MAC address, or the corresponding ARP replies, may not be delivered. The router cannot resolve the gateway MAC address, preventing instances from reaching external networks.

DeployStack automatically applies the corresponding correction based on the configured Neutron networking driver:

- **OVN:** Updates the `Static_MAC_Binding` entries in the OVN Northbound Database, associating the external gateway IP address with its corresponding MAC address on the external router ports.
- **OVS:** Configures permanent ARP entries (`ip neigh replace ... nud permanent`) inside the corresponding Neutron router namespaces, ensuring that the external gateway IP resolves to the expected MAC address.

This procedure is performed automatically during deployment and does not require manual intervention.

**Hypervisor compatibility observations:**

- **VirtualBox:** Gateway MAC handling issues have been observed in tested deployments. The additional configuration implemented by DeployStack addresses these connectivity problems. Depending on the network adapter and bridging configuration, it may also be necessary to enable `Allow All` under **Settings → Network → Advanced → Promiscuous Mode**.
- **VMware Workstation Pro:** No equivalent gateway MAC handling issues have been observed in tested deployments. No additional manual configuration has been necessary.

> [!NOTE]
> These observations are based on tested environments and may vary depending on hypervisor versions, virtual network adapter configuration, and network topology. The additional gateway MAC correction is not necessarily required in every virtualized or physical environment.
>
> In particular, VirtualBox Wi-Fi bridging may have additional MAC filtering limitations that cannot always be resolved by enabling Promiscuous Mode.

> [!TIP]
> If instances cannot access external networks, verify gateway reachability, ARP/neighbor entries, Neutron SNAT rules, and connectivity from the Neutron router namespace before attempting manual network modifications.

#### Loopback device race conditions on storage nodes

When you start an All-In-One deployment without reviewing the generated YAML, DeployStack assigns the **first available loop device** to the `[SERVICE]_VOLUME_LVM_IMAGE_FILE_PATH` parameter (for Cinder and Manila). However, before the LVM installation completes, that loop device may be claimed by a **snap-managed application**. When DeployStack then tries to attach the sparse disk image to it, the device is already in use and **the deployment fails**.

> [!WARNING]
> This is most likely on Ubuntu-based systems with snap packages installed, and when using Path 1 (`--allinone`) or Path 2 without checking the generated file.

**Solution:** before deploying, edit the configuration file and change the `/dev/loopX` value of the `[SERVICE]_VOLUME_LVM_IMAGE_FILE_PATH` parameters (see the [Configuration File Reference](Configuration-File)) to a much higher number, so the device stays free for the whole deployment:

```yaml
# Example: `losetup -f` returned /dev/loop8, so start from /dev/loop13
CINDER_VOLUME_LVM_IMAGE_FILE_PATH: /dev/loop13
MANILA_VOLUME_LVM_IMAGE_FILE_PATH: /dev/loop14
```

> [!TIP]
> To choose the loop device numbers, run `losetup -f` to find the first free one (e.g. `/dev/loop8`), then add **5** as a safety margin (`/dev/loop13`). If you have multiple LVM backends (e.g. several Cinder backends), assign each one a **different, consecutive** number (`/dev/loop13`, `/dev/loop14`, ...), making sure there are no duplicates.

> [!NOTE]
> After a reboot, the loopback service installed at the end of the deployment reassigns the loop device to the first available slot, so this change only matters during the deploy.

#### Compatibility notes

When deploying OpenStack on different Ubuntu releases and Debian distros, you may encounter compatibility issues. Most of them are **fixed automatically during deployment**, but some releases may require manual attention or have known limitations.

> [!NOTE]
> Before deploying, check the [Compatibility Notes](https://st3vsoft.github.io/DeployStack/docs/Compatibility%20Notes/) page for known issues and workarounds specific to your Ubuntu release.

---

*For issues or contributions, visit the [project repository](https://github.com/St3vSoft/DeployStack).*
