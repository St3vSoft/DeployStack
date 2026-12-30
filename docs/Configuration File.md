# Configuration File Reference

The configuration file is a YAML file that controls every aspect of the OpenStack deployment. It can be generated automatically with:

```bash
deploystack deploy --allinone --generate-only
```

Or as an empty template to fill in manually with:

```bash
deploystack generate-config ~/openstack-config.yaml
```

Once ready, start the deployment with:

```bash
deploystack deploy --config-file <path>
```

---

## Table of Contents

- [passwords](#passwords)
- [network](#network)
- [Loopback Storage Persistence](#loopback-storage-persistence)
- [neutron](#neutron)
  - [Open vSwitch bridge architecture](#open-vswitch-bridge-architecture)
- [cinder](#cinder)
- [manila](#manila)
- [heat](#heat)
- [compute](#compute)
- [optional_services](#optional_services)
- [openstack](#openstack)

---

## `passwords`

All passwords used during deployment. All fields must be filled in before starting the deployment.

| Key | Description |
|---|---|
| `ADMIN_PASSWORD` | Password for the OpenStack `admin` user. |
| `SERVICE_PASSWORD` | Shared password for internal OpenStack services (Nova, Neutron, Cinder, etc.). |
| `RABBITMQ_PASSWORD` | Password for the RabbitMQ message broker. |
| `DATABASE_PASSWORD` | Password for the MariaDB/MySQL OpenStack services databases. |
| `DEMO_PASSWORD` | Password for the OpenStack `demo` user. |

**Example:**

```yaml
passwords:
  ADMIN_PASSWORD: "MyAdminSecret"
  SERVICE_PASSWORD: "MyServiceSecret"
  RABBITMQ_PASSWORD: "MyRabbitSecret"
  DATABASE_PASSWORD: "MyDBSecret"
  DEMO_PASSWORD: "MyDemoSecret"
```

---

## `network`

Host network configuration. These values are automatically populated when using `--allinone`, as the tool auto-detects the active network interface (unless overridden with `--os-management-interface` / `--os-management-gateway`).

| Key | Description |
|---|---|
| `HOST_IP` | IP address of the host machine (e.g. `192.168.1.100`). |
| `HOST_IP_NETMASK` | Netmask of the host network (e.g. `255.255.255.0`). |
| `HOST_IP_CIDR` | Host IP in CIDR notation (e.g. `192.168.1.100/24`). |
| `HOST_MGMT_GATEWAY` | Optional gateway for the management network. When set, the gateway is configured on `HOST_MGMT_INTERFACE`. The public bridge does not receive an IP address or gateway. |
| `HOST_DEFAULT_GATEWAY` | The default gateway for the host. When set, the IP address of the public interface is moved to the public bridge (`br-ex`), which is configured in `static` mode with this gateway. |
| `HOST_DNS_SERVERS` | The host's DNS server(s) (e.g. `8.8.8.8`). |
| `HOST_MGMT_INTERFACE` | Name of the host's management network interface (e.g., `ens33`, `eth0`). |
| `HOST_DOMAIN` | Domain name assigned to the host (e.g., `openstack.cloud`). |

> [!WARNING]
> `HOST_MGMT_GATEWAY` and `HOST_DEFAULT_GATEWAY` are mutually exclusive: they should never be configured simultaneously, but at least one of them must be set to ensure the host has a default (L3) route, otherwise external connectivity will be lost.
>
> The management interface does not necessarily require a gateway, which keeps the management network isolated at the L2/L3 level from the network providing external connectivity.
>
> - If `HOST_MGMT_GATEWAY` is configured, the L3 gateway is assigned to the management interface, while the public bridge (`br-ex`), which operates at the L2 level as a bridge for bridging the physical interfaces, remains in `manual` mode without an IP address or gateway.
> - If `HOST_DEFAULT_GATEWAY` is configured, the public interface's IP address is preserved and assigned to `br-ex`, configured in `static` mode with `HOST_DEFAULT_GATEWAY` as the L3 gateway.

**Example — gateway on the management interface:**

```yaml
network:
  HOST_IP: "192.168.10.10"
  HOST_IP_NETMASK: "255.255.255.0"
  HOST_IP_CIDR: "192.168.10.10/24"
  HOST_MGMT_GATEWAY: "192.168.10.1"
  HOST_DNS_SERVERS:
    - 8.8.8.8
    - 8.8.4.4
  HOST_MGMT_INTERFACE: "eth0"
  HOST_DOMAIN: "openstack.cloud"
```

 In this configuration, the gateway is assigned to the management interface:

```
eth0 -> 192.168.10.10/24
         gateway 192.168.10.2

br-ex -> manual
         no IP
         no gateway
```

 **Example — default gateway on the public bridge:**

```yaml
network:
  HOST_IP: "192.168.10.10"
  HOST_IP_NETMASK: "255.255.255.0"
  HOST_IP_CIDR: "192.168.10.10/24"
  HOST_DEFAULT_GATEWAY: "192.168.1.1"
  HOST_DNS_SERVERS:
    - 8.8.8.8
    - 8.8.4.4
  HOST_MGMT_INTERFACE: "eth0"
  HOST_DOMAIN: "openstack.cloud"
```

 If the public interface has `192.168.1.10` before bridge creation, the resulting configuration is:

```
eth0 -> 192.168.10.10/24
         no gateway

br-ex -> 192.168.1.10
         gateway 192.168.1.1
```

> [!TIP]
>  The domain name configured in `network.HOST_DOMAIN` can be used to access OpenStack services and the Horizon Dashboard without directly using the management network IP address. Make sure the hostname resolves to the OpenStack host's management IP address.

> [!WARNING]
> If `HOST_MGMT_INTERFACE` is different from `OVN_PUBLIC_BRIDGE_INTERFACE` or `PUBLIC_BRIDGE_INTERFACE`, a dual-NIC topology will be automatically configured, with the two physical interfaces (L2) connected to separate L3 domains (management vs. public/external).

---

## Loopback Storage Persistence

> [!WARNING]
> **Loopback Storage Persistence**
>
> Services that use sparse/raw image files as virtual physical disks and attach them through Linux loop devices must not assume that a loop device path such as `/dev/loop0` remains stable across reboots.
>
> Loop devices are allocated dynamically by the kernel. Other services, including snap-managed applications, may claim lower-numbered loop devices before the storage service starts. As a result, the loop device assigned to an image file may differ after a reboot.
>
> Services using loopback-backed storage should identify the loop device associated with the backing image dynamically and re-attach the image to a free loop device during startup, rather than relying on a fixed `/dev/loopN` path.

---

## `neutron`

Neutron network service configuration. Supports two drivers: **OVS** (Open vSwitch) and **OVN** (Open Virtual Network).

| Key | Values | Description |
|---|---|---|
| `DRIVER` | `ovs`, `ovn` | Network driver to use for Neutron. |

### `neutron.ovs` — OVS-specific settings

Used only when `DRIVER` is set to `ovs`.

| Key | Default | Description |
|---|---|---|
| `CREATE_BRIDGES` | `yes` | Automatically create OVS bridges during deployment. |
| `PUBLIC_BRIDGE_INTERFACE` | — | Physical network interface to attach to the public bridge (auto-detected with `--allinone`). |
| `PUBLIC_BRIDGE` | `br-ex` | Name of the OVS bridge for the external/public network. |
| `TUNNEL_BRIDGE` | `br-tun` | Name of the OVS bridge used for tunnel-based tenant networks (VXLAN/GRE/Geneve). Required when using tunneling; not used for flat or VLAN networks. |
| `TENANT_BRIDGE` | `br-tenant` | Name of the OVS bridge for the internal flat tenant network. Only used with the OVS driver — OVN manages tenant bridging on its own. |

### `neutron.ovn` — OVN-specific settings

Used only when `DRIVER` is set to `ovn`.

| Key | Default | Description |
|---|---|---|
| `CREATE_BRIDGES` | `yes` | Automatically create OVS/OVN bridges during deployment. |
| `OVN_NB_PORT` | `6641` | Port for the OVN Northbound database. |
| `OVN_SB_PORT` | `6642` | Port for the OVN Southbound database. |
| `OVN_PUBLIC_BRIDGE_INTERFACE` | — | Physical interface to attach to the OVN public bridge. |
| `OVN_PUBLIC_BRIDGE` | `br-ex` | Name of the bridge for the external network. |
| `OVN_ENCAP_TYPE` | `geneve` | Encapsulation type: `geneve` or `vxlan`. |
| `OVN_L3_SCHEDULER` | `leastloaded` | L3 scheduling algorithm: `leastloaded` or `chance`. |
| `ENABLE_DISTRIBUTED_FLOATING_IP` | `no` | Enable distributed floating IPs (DVR-like with OVN). |

### `neutron.tenant_network` — Tenant network settings

Common to both OVS and OVN.

| Key | Default | Description |
|---|---|---|
| `TYPES` | `geneve` | List of enabled tenant network types. OVN supports `geneve`, `vxlan`, `vlan`, `flat`; OVS supports `geneve`,`vxlan`, `vlan`, `flat`. |
| `VNI_RANGE` | `"1:65536"` | Range of VXLAN/Geneve Virtual Network Identifiers (VNI) available for tenant networks. Used when `TYPES` contains `geneve` or `vxlan`. |
| `VLAN_RANGES` | `[]` | VLAN ranges available for tenant networks. Used when `TYPES` contains `vlan`. Leave empty otherwise. See [VLAN_RANGES entries](#vlan_ranges-entries). |
| `networks` | see example | Tenant networks created automatically during deployment. See [networks entries](#networks-entries). |

#### `VLAN_RANGES` entries

Each entry associates a physical network name with a range of VLAN IDs (or a flat tenant network) and the bridge that carries it:

- OVS: `bridge_mappings = <physnet>:<bridge>`
- OVN: `ovn-bridge-mappings = <physnet>:<bridge>`

| Key | Description |
|---|---|
| `physnet` | Physical network name (e.g. `physnet-tenant`). |
| `range` | VLAN ID range, `"<min>:<max>"` (e.g. `"100:199"`). |
| `bridge` | Bridge carrying the physical network (e.g. `br-tenant`). |

#### `networks` entries

Tenant networks are created automatically during deployment, after Neutron and the `public` network.

| Key | Required | Description |
|---|---|---|
| `name` | yes | Network name. |
| `type` | yes | Network type. Must be one of the values enabled in `TYPES`. |
| `physnet` | VLAN/Flat only | Physical network name; must match an entry in `VLAN_RANGES` or in `bridges` . |
| `bridge` | Flat Only | OVS bridge to attach this network to (e.g. `br-tenant2` |
| `segmentation_id` | VLAN only | VLAN ID; must fall within the matching `VLAN_RANGES` range. |
| `subnet_cidr` | yes | Subnet CIDR (e.g. `10.0.0.0/24`). |
| `gateway` | yes | Subnet gateway IP. |
| `dns_servers` | no | List of DNS servers. |
| `enable_dhcp` | no | Enable DHCP on the subnet. |
| `router` | no | Router name. If set, a router is created with its gateway on the `public` provider network and an interface on this tenant network. Several networks can share the same router name. |

#### Example

```yaml
neutron:
  tenant_network:
    TYPES:
      - geneve

    VNI_RANGE: "1:65536"
    networks:
      - name: "internal"
        type: "geneve"

        subnet_cidr: "10.0.0.0/24"
        gateway: "10.0.0.1"
        dns_servers:
          - 8.8.8.8
        enable_dhcp: true
```

> [!NOTE]
> For each entry in `networks`, the subnet is created with the name `<name>_subnet`, where `<name>` is the network `name`. For example, the `internal` network gets a subnet named `internal_subnet`.
> This name can be used as the value of `neutron.provider_networks.subnet.tenant_subnet`.

> [!NOTE]
> Additional private tenant networks can be connected to the main external network router by setting `router: internal_router` in their respective `networks` entries. This allows instances on these networks to access external networks, including the Internet.


### `neutron.provider_networks` — Provider networks

Defines the physical network mappings for Neutron. Each entry represents a provider network that Neutron will make available to instances.

| Key | Required | Description |
|---|---|---|
| `name` | Yes | Logical name of the provider network (e.g. `public`, `internal`). |
| `type` | Yes | Network type. Supported values: `flat`, `vlan`, `local`. |
| `bridge` | Required if `type != local` | OVS bridge to attach this network to (e.g. `br-eth2`). Must be omitted or ignored for `local` networks. |
| `physnet` | - | Physical network `name` used in Neutron (physical_network) and in the bridge mappings. _Defaults to name if omitted_. |
| `subnet` | Optional | Subnet definition for this network. See [subnet parameters](#provider-network-subnet-parameters) below. |

#### Provider network subnet parameters

When `subnet` is defined, the following keys are supported:

| Key | Required | Description |
|---|---|---|
| `cidr` | Yes | Network address in CIDR notation (e.g. `192.168.1.0/24`). |
| `gateway` | Optional | Gateway IP address. Must be within the CIDR. |
| `range.start` | Optional | First IP of the allocation pool. Must be within the CIDR and less than `range.end`. |
| `range.end` | Optional | Last IP of the allocation pool. Must be within the CIDR and greater than `range.start`. |
| `dns` | Optional | List of DNS server IP addresses. |
| `allow_dhcp` | Optional | Enable DHCP on this subnet. Accepted values: `yes` / `no` / `true` / `false`. Default: `yes`. |
| `is_external` | Optional | Mark this network as external (used for floating IPs). Default: `no`. |
| `attach_external_router` | Optional | Automatically attach this subnet to the external router. Default: `no`. |
| `tenant_subnet` | Optional | The name of the subnet of a tenant network—defined in `tenant_network.networks` that will be connected to its router |

> [!NOTE]
> If `is_external: yes` and `attach_external_router: yes`, DeployStack automatically configures the internal router's external gateway to this network, making the floating IP addresses immediately operational.

**Example — minimal flat network (no subnet):**

```yaml
provider_networks:
  - name: public
    bridge: br-ex
    type: flat
```

**Example — flat network with full subnet (floating IP pool):**

```yaml
provider_networks:
  - name: test-network
    bridge: br-eth2
    type: flat
    subnet:
      cidr: 192.168.10.0/24
      gateway: 192.168.10.1
      range:
        start: 192.168.10.200
        end: 192.168.10.250
      dns:
        - 1.1.1.1
        - 8.8.8.8
      allow_dhcp: yes
      is_external: yes
      attach_external_router: yes
```

**Example — isolated local network:**

```yaml
provider_networks:
  - name: isolated
    type: local
    subnet:
      cidr: 192.168.99.0/24
      gateway: 192.168.99.1
      range:
        start: 192.168.99.10
        end: 192.168.99.100
      allow_dhcp: true
```
> [!NOTE]  
> - Provider networks mapped to the default bridges (`br-ex` and `br-tenant`) must not include a `subnet` section — these are configured automatically via `neutron.public_network` and `neutron.tenant_network`; adding one here will be ignored or may cause conflicts.
> - Each provider network supports a single subnet, matching standard OpenStack practice where a provider network maps to one physical segment (flat or VLAN).
> - If the OVS driver is used with `tenant_network.TYPE: vxlan`, DeployStack creates the standard bridges `br-int`, `br-tun`, and `br-ex`. The optional `TENANT_BRIDGE` (`br-tenant`) is skipped, since VXLAN tenant networks don't need a dedicated internal flat-network bridge.

### Open vSwitch Bridge Architecture

When using the **OVS** Neutron driver, DeployStack may create several Open vSwitch bridges depending on the selected tenant network type:

| Bridge | Purpose |
|---|---|
| `br-int` | OpenStack integration bridge. Connects virtual machine ports, routers, DHCP agents, and other Neutron components. |
| `br-tun` | Tunnel bridge used for VXLAN and GRE tenant networks. |
| `br-ex` | External/provider network bridge used for floating IPs and external connectivity. |
| `br-tenant` | Optional provider bridge for internal flat networks. |

> [!NOTE]
> - `br-int` is the standard OpenStack integration bridge and is always required when using the OVS driver.
> - When `tenant_network.TYPE` is set to `vxlan`, DeployStack does not create the optional `br-tenant` bridge. VXLAN tenant traffic is handled through the standard OpenStack OVS architecture using `br-int` and `br-tun`, making an additional internal flat-network bridge unnecessary.

### `neutron.bridges` — Additional OVS bridges

Defines extra OVS bridges to create during deployment, beyond the default (`br-ex`, `br-int`, `br-tenant`, `br-tun`) . Useful when you have multiple provider networks mapped to different physical interfaces.

| Key | Required | Description |
|---|---|---|
| `name` |  Yes | Name of the OVS bridge to create (e.g. `br-test`). |
| `port` |  No | Physical network interface to attach to this bridge (e.g. `ens38`). |

**Example:**

```yaml
neutron:
  bridges:
    - name: br-eth2
      port: eth2
    - name: br-enp0s9
      port: enp0s9
```

> [!WARNING]
> * **Mandatory Exclusions:** Do NOT include internal bridges managed automatically by Neutron/OVN (`br-int`, `br-tun` / `TUNNEL_BRIDGE`, `br-tenant` / `TENANT_BRIDGE`), nor the public/external bridge (`br-ex` / `PUBLIC_BRIDGE`), which is handled separately.
> * **What to Include:** Define only custom provider bridges here (e.g., `br-test`, `br-storage`).
> * **Connectivity Risk:** Each listed bridge will have its underlying port's IP configuration migrated to the bridge itself. Ensure the specified interface is **not the management interface (`HOST_MGMT_INTERFACE`)**, or you risk losing network connectivity to the host.


### `neutron.public_network` — External provider network settings

Defines the external provider network that Neutron will use to allocate floating IPs. This must match your actual physical network.

| Key | Description |
|---|---|
| `PUBLIC_SUBNET_CIDR` | CIDR of the public subnet (e.g. `192.168.10.0/24`). |
| `PUBLIC_SUBNET_RANGE_START` | First IP of the floating IP pool (e.g. `192.168.10.200`). |
| `PUBLIC_SUBNET_RANGE_END` | Last IP of the floating IP pool (e.g. `192.168.10.250`). |
| `PUBLIC_SUBNET_GATEWAY` | Gateway of the public subnet (e.g. `192.168.10.1`). |
| `PUBLIC_SUBNET_DNS_SERVERS` | DNS server(s) for instances (e.g. `8.8.8.8`). |

**Example:**

```yaml
public_network:
  PUBLIC_SUBNET_CIDR: "192.168.10.0/24"
  PUBLIC_SUBNET_RANGE_START: "192.168.10.200"
  PUBLIC_SUBNET_RANGE_END: "192.168.10.250"
  PUBLIC_SUBNET_GATEWAY: "192.168.10.1"
  PUBLIC_SUBNET_DNS_SERVERS:
    - 8.8.8.8
```

---

### `default_security_group` — Rules for the default security group

**`defaults.remote_ip_prefix`** — Source CIDR applied to all rules. `0.0.0.0/0` allows access from any IP.

**`services`** — List of predefined services with their rules:

| Service | Port | Protocol | Default |
|---|---|---|---|
| `ssh` | 22 | TCP | enabled |
| `icmp` | — | ICMP | enabled |
| `http` | 80 | TCP | disabled |
| `https` | 443 | TCP | disabled | 

Setting `enabled: true` on a service automatically creates the corresponding ingress rule in the security group. Services with `enabled: false` are ignored but can be enabled by modifying the configuration before deployment.

> [!TIP]
> Only SSH and ICMP are enabled by default for security reasons. HTTP and HTTPS are included as a reference for web scenarios, but must be explicitly enabled.

**Example:**

```yaml
default_security_group:
  defaults:
    remote_ip_prefix: "0.0.0.0/0"

  services:
    ssh:
      enabled: true
      port: 22
      protocol: tcp

    icmp:
      protocol: icmp
      enabled: true

    http:
      enabled: false
      port: 80
      protocol: tcp

    https:
      enabled: false
      port: 443
      protocol: tcp
```

---

## `manila`

Shared Filesystems (Manila) configuration.

> [!NOTE]
> **Note:** Manila is only deployed if `optional_services.INSTALL_MANILA` is set to `yes`.

| Key | Values | Description |
|---|---|---|
| `BACKEND` | `generic`, `lvm` | Manila backend to use. `generic` creates share servers using Nova service instances (more complex, multi-node); `lvm` exports shares directly from the storage node using LVM (simple, single-node). |
| `INSTALL_DASHBOARD` | `yes`, `no` | Install the Horizon plugin (`python3-manila-ui`)
| `CREATE_SHARES` | `yes`, `no` | Automatically create Manila shares defined in the configuration (`yes`/`no`).
| `SHARE_PROTOCOLS` | e.g. `NFS`, `CIFS` | List of enabled supported share protocols. |
| `SHARE_HELPERS` | — | List mapping each share protocol to its Manila helper class (e.g. `NFSHelper`, `NASHelper` for CIFS). |

### `manila.backends.generic`

Used only when `BACKEND` is set to `generic`.

| Key | Description |
|---|---|
| `BACKEND_NAME` | Identifier for this backend. |
| `SERVICE_IMAGE_NAME` | Name of the Glance image used to spin up Manila service instances. |
| `INTERFACE_DRIVER` | Network interface driver for service instances (e.g. `manila.network.linux.interface.OVSInterfaceDriver`). |
| `CONNECT_SHARE_SERVER_TO_TENANT_NETWORK` | Whether to attach the share server directly to the tenant network (`yes`/`no`). |
| `service_networks` | List of Neutron networks used for Manila service instances (`name` + `neutron_network`). |
| `SERVICE_IMAGE_AUTHENTICATION.AUTH_METHOD` | Authentication method used by Manila to access service instances (`ssh_key` / `password`). |
| `SERVICE_IMAGE_AUTHENTICATION.SERVICE_INSTANCE_USER` | Username used by Manila to authenticate to service instances. |
| `SERVICE_IMAGE_AUTHENTICATION.SERVICE_INSTANCE_PASSWORD` | Password used by Manila when `AUTH_METHOD` is set to `password`. |
| `SERVICE_IMAGE_AUTHENTICATION.SERVICE_INSTANCE_PRIVATE_KEY` | Path to the private SSH key used by Manila to authenticate to service instances when `AUTH_METHOD` is set to `ssh_key`. |
| `SERVICE_IMAGE_AUTHENTICATION.SERVICE_INSTANCE_PUBLIC_KEY` | Path to the public SSH key corresponding to `SERVICE_INSTANCE_PRIVATE_KEY`, used by Manila when configuring SSH key-based authentication. |
| `SERVICE_INSTANCE_FLAVOR` | Nova flavor used for Manila service instances: `NAME`, `ID`, `RAM`, `VCPUS`, `DISK`. |

> [!WARNING]
> SSH key authentication may occasionally fail when Manila uses the Generic Driver, even when the configured key works correctly with a manual SSH connection. In particular, Manila's SSH connection handling may report key-related or connection errors while deploying share instances.
>
>  If share deployment fails when using `AUTH_METHOD: "ssh_key"` and the SSH key configuration has been verified, it is recommended to switch the authentication method to `password`:
>
>
> ```yaml
> SERVICE_IMAGE_AUTHENTICATION:
>     AUTH_METHOD: "password"
>     SERVICE_INSTANCE_USER: "manila"
>     SERVICE_INSTANCE_PASSWORD: "manila"
> ```
>
>  This provides an alternative authentication method when SSH key-based authentication is not working reliably in the Manila deployment.


### `manila.backends.lvm`

Used only when `BACKEND` is set to `lvm`.

| Key | Description |
|---|---|
| `BACKEND_NAME` | Identifier for this backend. |
| `SHARE_DRIVER` | Manila share driver class (`manila.share.drivers.lvm.LVMShareDriver`). |
| `SHARE_EXPORT_IP` | Private IP address used to export shares (e.g. NFS/CIFS mount address). |
| `SHARE_TENANT_NETWORK_CIDRS` | Tenant network(s) CIDR reachable by the Manila LVM backend. |
| `samba.SAMBA_SERVER_USER` | Username for the Samba server (_used for CIFS shares_). |
| `samba.SAMBA_SERVER_USER_PASSWORD` | Password for the Samba server user. |
| `storage.SHARE_VOLUME_GROUP` | Name of the LVM volume group used for Manila shares. |
| `storage.PHYSICAL_VOLUME` | Path to a real block device to use as LVM backend (e.g. `/dev/sdc`). If set, loopback settings below are ignored. |
| `storage.loopback.MANILA_LVM_IMAGE_FILE_PATH` | Path of the loopback image file on disk (used only if `PHYSICAL_VOLUME` is not set). |
| `storage.loopback.MANILA_LVM_IMAGE_SIZE_IN_GB` | Size of the loopback image in GB. |
| `storage.loopback.MANILA_LVM_LOOP_PATH` | Loopback device path. |

> [!NOTE]
> `MANILA_LVM_LOOP_PATH` is not guaranteed to remain stable across reboots. The loop device may be reassigned by the kernel, so services using loopback-backed storage should dynamically identify and re-attach their backing image. See [Loopback Storage Persistence](#loopback-storage-persistence) for details.


### `manila.share_types`

Share types to create automatically during the deployment.

| Key | Description |
|---|---|
| `name` | Name of the share type. |
| `is_public` | Whether the share type is publicly visible (`yes`/`no`). |
| `extra_specs` | List of extra specs, e.g. `driver_handles_share_servers`, `snapshot_support`, `create_share_from_snapshot_support`, `revert_to_snapshot_support`, `mount_snapshot_support`. |

### `manila.shares`

Shares to create automatically during the deployment.

| Key | Description |
|---|---|
| `name` | Name of the share. |
| `share_type` | Share type to use (must match an entry in `share_types`). |
| `share_protocol` | Protocol of the share (e.g. `NFS`, `CIFS`). |
| `share_size` | Size of the share in GB. |
| `is_public` | Whether the share is publicly visible (`yes`/`no`). |
| `share_network` | Name of the Manila service network to use. (_Required only for backends with DHSS enabled (e.g. Generic backend). Omit for LVM._) |
| `access_rules` | List of access rules: `type` (e.g. `ip`), `access` (e.g. CIDR), `level` (`rw`/`ro`). |

**Example (LVM backend, single-node):**

```yaml
manila:
  BACKEND: lvm
  CREATE_SHARES: yes
  SHARE_PROTOCOLS:
    - NFS
  SHARE_HELPERS:
    - NFS:
        name: manila.share.drivers.helpers.NFSHelper

  backends:
    lvm:
      BACKEND_NAME: lvm
      SHARE_DRIVER: manila.share.drivers.lvm.LVMShareDriver
      SHARE_EXPORT_IP: 172.20.10.10

      storage:
        SHARE_VOLUME_GROUP: manila-volumes

        loopback:
          MANILA_LVM_IMAGE_FILE_PATH: /var/lib/manila/manila-volumes.img
          MANILA_LVM_IMAGE_SIZE_IN_GB: 10
          MANILA_LVM_LOOP_PATH: /dev/loop0

  share_types:
    - name: default_share_type
      is_public: yes
      extra_specs:
        - driver_handles_share_servers: no

  shares:
    - name: default_share
      share_type: default_share_type
      share_protocol: NFS
      share_size: 5
      is_public: yes
      access_rules:
        - access: 10.0.0.0/24
          type: ip
          level: rw
```

**Example (LVM backend, single-node) with CIFS protocol:**

```yaml
manila:
  BACKEND: lvm
  CREATE_SHARES: yes
  SHARE_PROTOCOLS:
    - NFS
    - CIFS
  SHARE_HELPERS:
    - NFS:
        name: manila.share.drivers.helpers.NFSHelper
    - CIFS:
        name: manila.share.drivers.helpers.NASHelper

  backends:
    lvm:
      BACKEND_NAME: lvm
      SHARE_DRIVER: manila.share.drivers.lvm.LVMShareDriver
      SHARE_EXPORT_IP: 172.20.10.10

      samba:
        SAMBA_SERVER_USER: samba-user
        SAMBA_SERVER_USER_PASSWORD: MySambaSecret!

      storage:
        SHARE_VOLUME_GROUP: manila-volumes

        loopback:
          MANILA_LVM_IMAGE_FILE_PATH: /var/lib/manila/manila-volumes.img
          MANILA_LVM_IMAGE_SIZE_IN_GB: 10
          MANILA_LVM_LOOP_PATH: /dev/loop0

  share_types:
    - name: default_share_type
      is_public: yes
      extra_specs:
        - driver_handles_share_servers: no

  shares:
    - name: default_share
      share_type: default_share_type
      share_protocol: NFS
      share_size: 5
      is_public: yes
      access_rules:
        - access: 10.0.0.0/24
          type: ip
          level: rw

    - name: default_cifs_share
      share_type: default_share_type
      share_protocol: CIFS
      share_size: 5
      is_public: yes
      access_rules:
        - access: samba-user
          type: user
          level: "rw"

```

**Example (Generic backend, multi-node DHSS):**

```yaml
manila:
  BACKEND: generic
  CREATE_SHARES: yes
  SHARE_PROTOCOLS:
  - NFS
  SHARE_HELPERS:
  - NFS:
      name: manila.share.drivers.helpers.NFSHelper
  backends:
    generic:
      BACKEND_NAME: generic

      SERVICE_IMAGE_NAME: manila-service-image

      INTERFACE_DRIVER: manila.network.linux.interface.OVSInterfaceDriver

      CONNECT_SHARE_SERVER_TO_TENANT_NETWORK: yes

      service_networks:
      - name: manila_internal_service_network
        neutron_network: internal
      - name: manila_public_service_network
        neutron_network: public

      SERVICE_INSTANCE_FLAVOR:
        NAME: manila-service-flavor
        ID: 10
        RAM: 1024
        VCPUS: 1
        DISK: 10

      SERVICE_IMAGE_AUTHENTICATION:
        AUTH_METHOD: "ssh_key"

        SERVICE_INSTANCE_PRIVATE_KEY: "/etc/manila/ssh/id_manila"
        SERVICE_INSTANCE_PUBLIC_KEY: "/etc/manila/ssh/id_manila.pub"

  share_types:
  - name: default_share_type
    is_public: yes
    extra_specs:
    - driver_handles_share_servers: yes
  shares:
  - name: default_nfs_internal_share
    share_protocol: NFS
    share_size: 5
    share_type: default_share_type
    is_public: yes
    share_network: manila_internal_service_network
    access_rules:
    - access: 10.0.0.0/24
      level: rw
      type: ip
    - access: 192.168.1.0/24
      level: rw
      type: ip
    - access: 10.254.0.0/28
      level: rw
      type: ip
  - name: default_nfs_public_share
    share_protocol: NFS
    share_size: 5
    share_type: default_share_type
    is_public: yes
    share_network: manila_public_service_network
    access_rules:
    - access: 10.0.0.0/24
      level: rw
      type: ip
    - access: 192.168.1.0/24
      level: rw
      type: ip
    - access: 10.254.0.0/28
      level: rw
      type: ip
```

**Example (Generic backend, multi-node DHSS) with CIFS protocol:**

```yaml
manila:
  BACKEND: generic
  CREATE_SHARES: yes
  SHARE_PROTOCOLS:
  - NFS
  - CIFS
  SHARE_HELPERS:
  - NFS:
      name: manila.share.drivers.helpers.NFSHelper
  - CIFS:
      name: manila.share.drivers.helpers.NASHelper
  backends:
    generic:
      BACKEND_NAME: generic

      SERVICE_IMAGE_NAME: manila-service-image

      INTERFACE_DRIVER: manila.network.linux.interface.OVSInterfaceDriver

      CONNECT_SHARE_SERVER_TO_TENANT_NETWORK: yes

      service_networks:
      - name: manila_internal_service_network
        neutron_network: internal
      - name: manila_public_service_network
        neutron_network: public

      SERVICE_INSTANCE_FLAVOR:
        NAME: manila-service-flavor
        ID: 10
        RAM: 1024
        VCPUS: 1
        DISK: 10

      SERVICE_IMAGE_AUTHENTICATION:
        AUTH_METHOD: "ssh_key"

        SERVICE_INSTANCE_PRIVATE_KEY: "/etc/manila/ssh/id_manila"
        SERVICE_INSTANCE_PUBLIC_KEY: "/etc/manila/ssh/id_manila.pub"
        
  share_types:
  - name: default_share_type
    is_public: yes
    extra_specs:
    - driver_handles_share_servers: yes
  shares:
  - name: default_nfs_internal_share
    share_protocol: NFS
    share_size: 5
    share_type: default_share_type
    is_public: yes
    share_network: manila_internal_service_network
    access_rules:
    - access: 10.0.0.0/24
      level: rw
      type: ip
    - access: 192.168.1.0/24
      level: rw
      type: ip
    - access: 10.254.0.0/28
      level: rw
      type: ip
  - name: default_nfs_public_share
    share_protocol: NFS
    share_size: 5
    share_type: default_share_type
    is_public: yes
    share_network: manila_public_service_network
    access_rules:
    - access: 10.0.0.0/24
      level: rw
      type: ip
    - access: 192.168.1.0/24
      level: rw
      type: ip
    - access: 10.254.0.0/28
      level: rw
      type: ip
    - name: default_cifs_internal_share
    share_protocol: CIFS
    share_size: 5
    share_type: default_share_type
    is_public: yes
    share_network: manila_internal_service_network
    access_rules:
    - access: 10.0.0.0/24
      level: rw
      type: ip
    - access: 192.168.1.0/24
      level: rw
      type: ip
    - access: 10.254.0.0/28
      level: rw
      type: ip
  - name: default_cifs_public_share
    share_protocol: CIFS
    share_size: 5
    share_type: default_share_type
    is_public: yes
    share_network: manila_public_service_network
    access_rules:
    - access: 10.0.0.0/24
      level: rw
      type: ip
    - access: 192.168.1.0/24
      level: rw
      type: ip
    - access: 10.254.0.0/28
      level: rw
      type: ip
```

> [!NOTE]
> **CIFS Access Type Difference:**
> 
> Unlike the LVM backend—where CIFS shares require `type: user` authentication specifying only the target Samba username (passwords are not defined in `access_rules`)—the Generic driver (`NASHelper`) supports network-level control via **`type: ip`** rules for CIFS shares. You do not need to provide `user` access credentials in the `access_rules` definition for the Generic backend.

> [!WARNING]
> Unlike the LVM backend's `default_share_type` example, the generic backend requires `driver_handles_share_servers: yes` in `extra_specs` — this tells Manila that the backend itself is responsible for creating and managing share server instances, which is exactly what the generic driver does.

---

## `cinder`

Block storage configuration for the Cinder service. Uses LVM as the default backend.

> [!NOTE]
> Cinder is only deployed if `optional_services.INSTALL_CINDER` is set to `yes`.
> Cinder Backup is only deployed if `cinder.ENABLE_CINDER_BACKUP` is set to `yes`, and requires `cinder.backup.DRIVER` to be set.


| Key | Default | Description |
|---|---|---|
| `ENABLE_CINDER_BACKUP` | `no` | Enable the Cinder Backup service for Cinder volumes. |
| `ENABLED_BACKENDS` | `lvm-1` | List of enabled Cinder backend identifiers. Each entry must reference a backend defined under `cinder.backends.<backend>`. |
| `DEFAULT_VOLUME_TYPE` | `iscsi` | Default Cinder volume type used when no volume type is explicitly specified. |

> [!NOTE]
> `ENABLED_BACKENDS` contains **backend identifiers**, not driver types.
> For example, `lvm-1`, `lvm-2`, and `nfs-1` are valid backend identifiers.
> The actual backend driver is specified by the `DRIVER` option under each backend definition.

### `cinder.backends.<backend>`

Each entry in `ENABLED_BACKENDS` must have a corresponding configuration section under `cinder.backends`.

Example:

```yaml
cinder:
  ENABLED_BACKENDS:
    - lvm-1
    - lvm-2
    - nfs-1

  backends:
    lvm-1:
      DRIVER: lvm
      BACKEND_NAME: lvm-1
      VOLUME_TYPE_NAME: iscsi

    lvm-2:
      DRIVER: lvm
      BACKEND_NAME: lvm-2
      VOLUME_TYPE_NAME: iscsi-2

    nfs-1:
      DRIVER: nfs
      BACKEND_NAME: nfs-1
      VOLUME_TYPE_NAME: nfs
```

 The `<backend>` identifier must be unique within `ENABLED_BACKENDS`.\
 The `DRIVER` option determines which backend-specific configuration is required.

### LVM backend

 The following options apply when `DRIVER` is set to `lvm`.

#### `cinder.backends.<backend>` with `DRIVER: lvm`

| Key | Default | Description |
| --- | --- | --- |
| `DRIVER` | `lvm` | Cinder volume backend driver. Must be set to `lvm` for an LVM backend. |
| `BACKEND_NAME` | — | Unique backend identifier used by Cinder and referenced by the corresponding volume type. |
| `VOLUME_TYPE_NAME` | `iscsi` | Cinder volume type associated with this backend. |
| `storage.VOLUME_GROUP` | `cinder-volumes` | Name of the LVM volume group used by this backend. |
| `storage.PHYSICAL_VOLUME` | — | Path to a real block device to use as the LVM physical volume, for example `/dev/sdb`. If set, loopback storage configuration is ignored. |
| `storage.loopback.CINDER_VOLUME_LVM_PHYSICAL_PV_LOOP_PATH` | `/dev/loop0` | Initial/default loopback device path used when `PHYSICAL_VOLUME` is not configured. |
| `storage.loopback.CINDER_VOLUME_LVM_IMAGE_FILE_PATH` | `/var/lib/cinder/cinder-volumes.img` | Path of the loopback image file on disk. |
| `storage.loopback.CINDER_VOLUME_LVM_IMAGE_SIZE_IN_GB` | `5` | Size of the loopback image in GB. |
| `TARGET_IP_ADDRESS` | — | IP address used by the iSCSI target. If empty, `network.HOST_IP` is used. |
| `VOLUME_CLEAR` | `zero` | Volume clearing strategy: `zero`, `shred`, or `none`. |
| `VOLUME_CLEAR_SIZE` | `1` | Amount of data to clear in MB. `0` clears the entire volume. |

> [!NOTE]
>  Multiple LVM backends are supported.\
>  Each backend must have its own `BACKEND_NAME` and `VOLUME_GROUP`.\
>  When loopback storage is used, each backend must also have its own loopback image and persistent loopback state.

Example:

```yaml
cinder:
  ENABLED_BACKENDS:
    - lvm-1
    - lvm-2

  DEFAULT_VOLUME_TYPE: iscsi

  backends:
    lvm-1:
      DRIVER: lvm
      BACKEND_NAME: lvm-1
      VOLUME_TYPE_NAME: iscsi
      storage:
        VOLUME_GROUP: cinder-volumes
      TARGET_IP_ADDRESS: 192.168.1.10
      VOLUME_CLEAR: zero
      VOLUME_CLEAR_SIZE: 1

    lvm-2:
      DRIVER: lvm
      BACKEND_NAME: lvm-2
      VOLUME_TYPE_NAME: iscsi-2
      storage:
        VOLUME_GROUP: cinder-volumes-2
      TARGET_IP_ADDRESS: 192.168.1.10
      VOLUME_CLEAR: zero
      VOLUME_CLEAR_SIZE: 1
```

> [!NOTE]
> `CINDER_VOLUME_LVM_PHYSICAL_PV_LOOP_PATH` is not guaranteed to remain stable across reboots. The loop device may be reassigned by the kernel, so services using loopback-backed storage should dynamically identify and re-attach their backing image. See [Loopback Storage Persistence](#loopback-storage-persistence) for details.

### NFS backend

The following options apply when `DRIVER` is set to `nfs`.

#### `cinder.backends.<backend>` with `DRIVER: nfs`

 | Key | Default | Description |
| --- | --- | --- |
| `DRIVER` | `nfs` | Cinder volume backend driver. Must be set to `nfs` for an NFS backend. |
| `BACKEND_NAME` | `nfs` | Unique backend identifier used by Cinder and referenced by the corresponding volume type. |
| `VOLUME_TYPE_NAME` | `nfs` | Cinder volume type associated with this backend. |
| `USE_EXTERNAL_SHARE` | `no` | Use an existing NFS share provided by an external NFS server. |
| `NFS_SHARE` | — | NFS export used to store Cinder volume files. |
| `MOUNT_POINT_BASE` | `/var/lib/cinder/mnt` | Local directory where the NFS share is mounted. |
| `MOUNT_OPTIONS` | — | Optional mount options passed to the NFS mount command. |
| `NFS_SPARSED_VOLUMES` | `sparse` | Controls how NFS volume files are allocated: `sparse` or `thick`. |
| `ratios.NFS_USED_RATIO` | `0.95` | Maximum fraction of the reported NFS capacity that Cinder can allocate. |
| `ratios.NFS_OVERSUB_RATIO` | `1.0` | Maximum over-subscription ratio for the NFS backend. |
| `ENABLE_SNAPSHOTS` | `yes` | Enable or disable Cinder volume snapshot support. |

Multiple NFS backends can be configured using different backend identifiers.

**Example:**
```yaml
cinder:
  ENABLED_BACKENDS:
    - nfs-1
    - nfs-2

  backends:
    nfs-1:
      DRIVER: nfs
      BACKEND_NAME: nfs-1
      VOLUME_TYPE_NAME: nfs
      USE_EXTERNAL_SHARE: no
      NFS_SHARE: 192.168.1.20:/export/cinder-volumes-1
      MOUNT_POINT_BASE: /var/lib/cinder/mnt/nfs-1
      NFS_SPARSED_VOLUMES: sparse
      ratios:
        NFS_USED_RATIO: 0.95
        NFS_OVERSUB_RATIO: 1.0
      ENABLE_SNAPSHOTS: yes

    nfs-2:
      DRIVER: nfs
      BACKEND_NAME: nfs-2
      VOLUME_TYPE_NAME: nfs-2
      USE_EXTERNAL_SHARE: yes
      NFS_SHARE: 192.168.1.21:/export/cinder-volumes-2
      MOUNT_POINT_BASE: /var/lib/cinder/mnt/nfs-2
      NFS_SPARSED_VOLUMES: sparse
      ratios:
        NFS_USED_RATIO: 0.95
        NFS_OVERSUB_RATIO: 1.0
      ENABLE_SNAPSHOTS: yes
```

### Backend and volume type relationship

Every enabled backend must define a unique `BACKEND_NAME` and `VOLUME_TYPE_NAME`.

The `DEFAULT_VOLUME_TYPE` must match one of the configured backend volume types.

**Example:**
```yaml
cinder:
  ENABLED_BACKENDS:
    - lvm-1
    - lvm-2

  DEFAULT_VOLUME_TYPE: iscsi

  backends:
    lvm-1:
      DRIVER: lvm
      BACKEND_NAME: lvm-1
      VOLUME_TYPE_NAME: iscsi

      storage:
        VOLUME_GROUP: cinder-volumes

    lvm-2:
      DRIVER: lvm
      BACKEND_NAME: lvm-2
      VOLUME_TYPE_NAME: iscsi-2

      storage:
        VOLUME_GROUP: cinder-volumes-2
```

In this example:

- `iscsi` is associated with `lvm-1`.
- `iscsi-2` is associated with `lvm-2`.
- `iscsi` is the default volume type.

> [!WARNING]
> `BACKEND_NAME` values and `VOLUME_TYPE_NAME` values must be unique across all enabled Cinder backends.

### `cinder.backup`

| Key | Default | Description |
|---|---|---|
| `DRIVER` | — | Cinder backup driver to use: `posix`, `nfs` (`swift` planned for a future release). |
| `COMPRESSION_ALGORITHM` | `zlib` | Backup compression algorithm: `zlib`, `bz2`, `zstd`, `none`. |
| `BACKUP_FILE_SIZE` | `1999994880` | Maximum size of each backup file, in bytes. |
| `BACKUP_SHA_BLOCK_SIZE_BYTES` | `32768` | Block size, in bytes, used for SHA checksum calculation. |
| `BACKUP_WORKERS` | `1` | Number of concurrent backup operations. |

> [!WARNING]
> **`BACKUP_FILE_SIZE` and memory usage:** the default value
> (`1999994880` bytes, roughly 1.9 GiB) can cause very high RAM usage during
> backup and restore operations. On hosts with limited memory, such as
> single-node or test deployments, this can exhaust the available RAM and
> trigger the **OOM Killer**, which terminates the Cinder backup process and
> makes the backup or restore fail.
>
> If you see backups or restores failing unexpectedly, or `Out of memory`
> messages in `dmesg` / `journalctl`, **lower `BACKUP_FILE_SIZE`**, for
> example to `268435456` (256 MiB). Smaller values use less memory but
> produce more backup files.
>
> The value should remain a multiple of `BACKUP_SHA_BLOCK_SIZE_BYTES`.

### `cinder.backup.drivers.posix`

| Key | Default | Description |
|---|---|---|
| `BACKUP_PATH` | `/var/lib/cinder/backups` | Local (or mounted) filesystem path where backups are stored. |

### `cinder.backup.drivers.nfs`

| Key | Default | Description |
|---|---|---|
| `USE_EXTERNAL_SHARE` | `no` | Use an existing NFS share provided by an external NFS server. |
| `NFS_SHARE` | — | NFS export to mount for backups (e.g. `192.168.1.100:/export/cinder-backups`). |
| `MOUNT_POINT_BASE` | `/var/lib/cinder/cinder/backup` | Local mount point base for the NFS share. |
| `MOUNT_OPTIONS` | — | Optional extra NFS mount options. |

> [!WARNING]
>
> When using the `posix` driver (or `nfs` mounted locally on the same host), if backups are saved on the same disk or volume as the Cinder data, a physical disk failure will result in the loss of both the original volumes and their corresponding backups. For genuine protection against hardware failure, use external storage (such as NFS on a separate server or a future `swift` backend) or periodically replicate the `BACKUP_PATH` to an independent storage system.

**Example (loopback, no backup):**

```yaml
cinder:

  ENABLED_BACKENDS:
  - lvm-1

  DEFAULT_VOLUME_TYPE: iscsi

  lvm-1:
    BACKEND_NAME: "lvm-1"
    DRIVER: "lvm"
    VOLUME_TYPE_NAME: "iscsi"

    storage:
      loopback: 
        CINDER_VOLUME_LVM_PHYSICAL_PV_LOOP_PATH: /dev/loop0
        CINDER_VOLUME_LVM_IMAGE_FILE_PATH: /var/lib/cinder/cinder-volumes.img
        CINDER_VOLUME_LVM_IMAGE_SIZE_IN_GB: 20
      VOLUME_GROUP: cinder-volumes

    TARGET_IP_ADDRESS: ""  # defaults to network.HOST_IP
    VOLUME_CLEAR: zero
    VOLUME_CLEAR_SIZE: 1
```

**Example (physical volume, no backup):**

```yaml
cinder:
  ENABLED_BACKENDS:
  - lvm-1
  DEFAULT_VOLUME_TYPE: iscsi
  lvm-1:
    BACKEND_NAME: "lvm-1"
    DRIVER: "lvm"
    VOLUME_TYPE_NAME: "iscsi"

    storage:
      PHYSICAL_VOLUME: /dev/sdb
      VOLUME_GROUP: cinder-volumes

    TARGET_IP_ADDRESS: ""  # defaults to network.HOST_IP
    VOLUME_CLEAR: zero
    VOLUME_CLEAR_SIZE: 1
```

**Example (with Cinder Backup, posix driver):**

```yaml
cinder:
  ENABLE_CINDER_BACKUP: yes

  ENABLED_BACKENDS:
  - lvm-1

  DEFAULT_VOLUME_TYPE: iscsi

  lvm-1:
    BACKEND_NAME: "lvm-1"
    DRIVER: "lvm"
    VOLUME_TYPE_NAME: "iscsi"

    storage:
      PHYSICAL_VOLUME: /dev/sdb
      VOLUME_GROUP: cinder-volumes

    TARGET_IP_ADDRESS: ""
    VOLUME_CLEAR: zero
    VOLUME_CLEAR_SIZE: 1

  backup:
    DRIVER: posix
    drivers:
      posix:
        BACKUP_PATH: /var/lib/cinder/backups
    COMPRESSION_ALGORITHM: zlib
    BACKUP_WORKERS: 1

```

**Example (with Cinder Backup, nfs driver):**

```yaml
cinder:
  ENABLE_CINDER_BACKUP: yes

  ENABLED_BACKENDS:
  - lvm-1
  
  DEFAULT_VOLUME_TYPE: iscsi

  lvm-1:
    BACKEND_NAME: "lvm-1"
    DRIVER: "lvm"
    VOLUME_TYPE_NAME: "iscsi"

    storage:
      PHYSICAL_VOLUME: /dev/sdb
      VOLUME_GROUP: cinder-volumes

    TARGET_IP_ADDRESS: ""
    VOLUME_CLEAR: zero
    VOLUME_CLEAR_SIZE: 1

  backup:
    DRIVER: nfs
    drivers:
      nfs:
        USE_EXTERNAL_SHARE: no
        NFS_SHARE: 192.168.1.100:/export/cinder-backups
        MOUNT_POINT_BASE: /var/lib/cinder/cinder/backup
    COMPRESSION_ALGORITHM: zlib
    BACKUP_WORKERS: 1
```

---

## `heat`

> [!NOTE]
> Heat is only deployed if `optional_services.INSTALL_HEAT` is set to `yes`.

Heat (Orchestration) service configuration.

| Key | Default | Description |
|---|---|---|
| `INSTALL_DASHBOARD` | `yes` | Enable or disable the Heat dashboard integration with Horizon. |
| `API_PORT` | `8004` | Port used by the Heat Orchestration API. |
| `CFN_API_PORT` | `8000` | Port used by the Heat CloudFormation API. |
| `ENGINE_WORKERS` | `2` | Number of Heat engine worker processes. |
| `STACK_DOMAIN_NAME` | `heat` | Keystone domain used for Heat stack users. |
| `STACK_DOMAIN_ADMIN` | `heat_domain_admin` | Username of the administrator managing the Heat stack domain. |
| `STACK_DOMAIN_ADMIN_PASSWORD` | *(auto-generated)* | Password for the Heat stack domain administrator. |
| `STACK_OWNER_ROLE` | `heat_stack_owner` | Role assigned to users who own and manage Heat stacks. |
| `STACK_USER_ROLE` | `heat_stack_user` | Role assigned to users created by Heat. |

**Example:**

```yaml
heat:
  INSTALL_DASHBOARD: 'yes'
  API_PORT: 8004
  CFN_API_PORT: 8000
  ENGINE_WORKERS: 4
  STACK_DOMAIN_NAME: heat
  STACK_DOMAIN_ADMIN: heat_domain_admin
  STACK_DOMAIN_ADMIN_PASSWORD: MyAdminSecret!
  STACK_OWNER_ROLE: heat_stack_owner
  STACK_USER_ROLE: heat_stack_user
```

---

## `compute`

Nova compute configuration.

| Key | Default | Description |
|---|---|---|
| `NOVA_COMPUTE_VIRT_TYPE` | `kvm` | Virtualization type. Use `kvm` on bare metal, `qemu` inside a virtual machine (nested virtualization). |
| `CPU_ALLOCATION_RATIO` | `1.5` | Overcommit ratio for vCPUs (e.g. `4.0` means 4 vCPUs per physical core). |
| `RAM_ALLOCATION_RATIO` | `1.5` | Overcommit ratio for RAM. |
| `DISK_ALLOCATION_RATIO` | `1.5` | Overcommit ratio for disk. |
| `ALLOW_RESIZE_TO_SAME_HOST` | `no` | Allow resize operations to be performed on the same compute host. |

---

## `optional_services`

Controls which optional OpenStack services are installed.

| Key | Default | Description |
|---|---|---|
| `INSTALL_CINDER` | `yes` | Install the Cinder block storage service. |
| `INSTALL_MANILA` | `no` | Install the Manila shared filesystems service. |
| `INSTALL_HEAT` | `no` | Install the Heat Orchestration service. |
| `INSTALL_HORIZON` | `yes` | Install the Horizon web dashboard. |

> [!TIP]
> **Coming soon:** Octavia (Load Balancer), Barbican (Key Manager).

---

## `openstack`

General OpenStack deployment settings.

| Key | Default | Description |
|---|---|---|
| `OPENSTACK_RELEASE` | `caracal` | OpenStack release to deploy. |
| `REGION_NAME` | `RegionOne` | Name of the OpenStack region. |

---

*For issues or contributions, visit the [project repository](https://github.com/St3vSoft/DeployStack).*