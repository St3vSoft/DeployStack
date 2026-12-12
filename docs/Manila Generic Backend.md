# Manila Generic Backend

This page describes how the **generic backend** for Manila works in DeployStack — a more complex, multi-node-capable setup where share servers run as dedicated Nova service instances, rather than being exported directly from the storage host as with the [LVM backend](Manila-LVM-Backend#Manila-LVM-Backend).

---

## Overview

With the generic backend, Manila doesn't export shares from the control/storage node itself. Instead, for each share network it needs, Manila spins up a **service instance** — a small Nova VM — which acts as the actual NFS/CIFS share server.

1. A Glance image (`SERVICE_IMAGE_NAME`) is used to boot these service instances.
2. Each service instance is attached to a Neutron network defined under `service_networks`, using the driver specified in `INTERFACE_DRIVER` (e.g. `OVSInterfaceDriver`) to manage its networking.
3. If `CONNECT_SHARE_SERVER_TO_TENANT_NETWORK` is set to `yes`, the share server is connected directly to the tenant network requesting the share, rather than routing through a separate service network path.
4. Once running, the service instance itself becomes the NFS/CIFS endpoint that tenant instances mount against — unlike the LVM backend, there is no single fixed `SHARE_EXPORT_IP`; each share server instance gets its own address on the network it's attached to.

![alt text](image-5.png)

> [!NOTE]
> Because each share server is a full Nova instance, the generic backend has meaningfully higher resource and complexity overhead than the LVM backend. It's the right choice when share servers need to be isolated per-tenant or per-network, or when you're deploying across multiple compute nodes; for a simple single-node lab, the [LVM backend](Manila-LVM-Backend#Manila-LVM-Backend) is usually simpler to operate.

---

## Service networks

`service_networks` defines the Neutron networks used to reach the Manila service instances.

| Key | Description |
|---|---|
| `name` | Logical name for this service network entry. |
| `neutron_network` | Name of the existing Neutron network to use (must already be defined, e.g. under `neutron.provider_networks`). |

You can define more than one entry — for example, an internal network for management/control traffic and a public network for external reachability, as in the default configuration (`manila_internal_service_network` and `manila_public_service_network`).

---

## Service instance flavor

`SERVICE_INSTANCE_FLAVOR` defines the Nova flavor used to boot each Manila service instance.

| Key | Description |
|---|---|
| `NAME` | Name of the flavor. |
| `ID` | Numeric flavor ID. |
| `RAM` | RAM in MB. |
| `VCPUS` | Number of vCPUs. |
| `DISK` | Disk size in GB. |

This flavor is created automatically by DeployStack if it doesn't already exist, and is used exclusively for Manila service instances — it's independent from any flavors used for regular tenant workloads.

---

## Accessing shares

Unlike the LVM backend, the generic backend exposes two distinct access paths depending on which `service_network` the share is attached to.

| Share network | Reachable from the **host** | Reachable from **instances** |
|---|---|---|
| `manila_internal_service_network` | `10.254.0.0/28` | `10.0.0.0/24` (tenant network) |
| `manila_public_service_network` | Public IP of the service instance | Public IP of the service instance |

- Shares created on **`manila_internal_service_network`** are reachable from the host itself via the `10.254.0.0/28` range, and from tenant instances via the `10.0.0.0/24` tenant network.
- Shares created on **`manila_public_service_network`** are reachable both from the host and from instances using the same public IP assigned to the share server instance.

### Mounting

Mounting works the same way described in the [LVM backend](Manila-LVM-Backend#Manila-LVM-Backend) — install `nfs-common`/`nfs-utils` or `cifs-utils` depending on your distro, then mount using the appropriate IP from the table above in place of `SHARE_EXPORT_IP`.

> [!NOTE]
> For **CIFS** shares on the generic backend, authentication is simplified: specify the `root` user with no password.
>
> ```bash
> sudo mount -t cifs //10.0.0.0/share_name /mnt/manila-share -o username=root,password=
> ```


> [!WARNING]
>  **Service instance lifecycle and host reboots**
>
>  Since each Manila service instance is a standard Nova VM, it is subject to the same lifecycle as any other Nova instance. If the compute node hosting a service instance reboots, the service instance is temporarily stopped and must be restarted once the compute node comes back online.
>
>  To automatically restore service instances that were running prior to the compute node reboot, DeployStack automatically enables the following option on the compute node:
>
>
> ```ini
> [DEFAULT]
> resume_guests_state_on_host_boot = true
> ```
>
>  This option restores only those guest instances that were running before the host rebooted. Instances that were already in the `SHUTOFF` state prior to the reboot are not automatically started.
>
>  This is particularly important for the Manila generic backend: if a service instance remains in the `SHUTOFF` state, the NFS/CIFS shares exported by that instance will be unavailable until the instance itself is restarted; otherwise, they might remain stuck in the `ensuring` state following a reboot.
>
>  If standard tenant instances are also present on the same compute nodes, please note that this Nova option applies to all instances on the node that were running prior to the restart—not just the Manila service instances, given that this is a single-node deployment.

---

*For issues or contributions, visit the [project repository](https://github.com/St3vSoft/DeployStack).*
