# Manila LVM Backend

This page describes how the **LVM backend** for Manila works in DeployStack — a simple, single-node file-share setup that doesn't require spinning up Nova service instances (unlike the `generic` backend).

---

## Overview

With the LVM backend, Manila exports shares directly from the storage node itself. To make these shares reachable from instances, DeployStack sets up a dedicated internal network path:

1. A new OVS bridge, **`br-shares`**, is created on the host.
2. Only the ports required for file sharing are opened on this bridge:
   - **2049/TCP** — NFS
   - **445/TCP** — CIFS/Samba
3. An **internal** (non-external) Neutron network is created on top of `br-shares`, with its own subnet.
4. This subnet is attached to the main internal router, making it reachable from tenant instances without needing a floating IP.
5. `SHARE_EXPORT_IP` is the private IP address assigned on this subnet — it's the address instances use to mount NFS or CIFS shares.

This keeps share traffic isolated from the public/provider network and from other tenant traffic, while still being reachable from any instance connected to the internal router.

![alt text](image-4.png)

> [!IMPORTANT]
> Since the network is internal-only, `SHARE_EXPORT_IP` is not reachable from outside the deployment (e.g. from the public network) unless explicitly routed — this is by design, to keep share access scoped to tenant instances.

> [!WARNING]
> DeployStack currently assumes the CIDR of `SHARE_EXPORT_IP` is always **/24**. Make sure the address you provide fits within a `/24` subnet on `br-shares` — other prefix lengths are not yet supported and may lead to an incorrect or non-functional network configuration.

---

## Storage backend: loopback or physical volume

Just like Cinder, the Manila LVM backend supports two storage modes under `manila.backends.lvm.storage`:

| Mode | Key | Description |
|---|---|---|
| **Physical volume** | `PHYSICAL_VOLUME` | Path to a real block device (e.g. `/dev/sdc`) to use as the LVM physical volume. When set, loopback settings are ignored. |
| **Loopback** | `MANILA_LVM_IMAGE_FILE_PATH`, `MANILA_LVM_IMAGE_SIZE_IN_GB`, `MANILA_LVM_LOOP_PATH` | Used only if `PHYSICAL_VOLUME` is empty. DeployStack creates a loopback image file and attaches it as a virtual block device to back the LVM volume group. |

In both cases, the resulting volume group is named per `storage.SHARE_VOLUME_GROUP`, mirroring how `cinder.lvm.VOLUME_GROUP` works for Cinder.

---

## CIFS support

For CIFS shares, the LVM backend uses Samba, configured under `manila.backends.lvm.samba`:

| Key | Description |
|---|---|
| `SAMBA_SERVER_USER` | Username for the Samba server. |
| `SAMBA_SERVER_USER_PASSWORD` | Password for the Samba server user. |

---

## Accessing shares from an instance

Once a share has been created and its access rules allow the instance's IP (see `access_rules` in the [main configuration reference](Configuration-File#manilabackendslvm)), you can mount it from within the instance.

### 1. Install the required client packages

**Debian / Ubuntu (apt):**

```bash
# NFS
sudo apt update
sudo apt install -y nfs-common

# CIFS
sudo apt update
sudo apt install -y cifs-utils
```

**RHEL / Fedora / CentOS (dnf):**

```bash
# NFS
sudo dnf install -y nfs-utils

# CIFS
sudo dnf install -y cifs-utils
```

### 2. Mount an NFS share

```bash
sudo mkdir -p /mnt/manila-share
sudo mount -t nfs SHARE_EXPORT_IP:/share_name /mnt/manila-share
```

To mount it automatically at boot, add an entry to `/etc/fstab`:

```
SHARE_EXPORT_IP:/share_name  /mnt/manila-share  nfs  defaults,_netdev  0  0
```

### 3. Mount a CIFS share

```bash
sudo mkdir -p /mnt/manila-share
sudo mount -t cifs //SHARE_EXPORT_IP/share_name /mnt/manila-share \
  -o username=samba-user,password=MySecretPassword!,vers=3.0
```

> [!WARNING]
> These examples assume a Linux instance. If you are mounting a CIFS share, remember that share paths use `\` (backslash) on Windows but `/` (forward slash) on Linux — replace `\` with `/` when adapting any Windows-style path, since the commands above are written for non-Windows instances.

> [!TIP]
> Use the credentials configured under `manila.backends.lvm.samba` (`SAMBA_SERVER_USER` / `SAMBA_SERVER_USER_PASSWORD`).

For automatic mounting at boot, store the credentials in a dedicated file instead of inline in `/etc/fstab`:

**1**. Create the credentials file in `/etc/manila-share-creds` with the following content, replacing the values with your actual host's Samba credentials:

```ini
username=samba-user
password=MySecretPassword!
```

**2**. Save and close the file, then restrict its permissions so only root can read it:

```bash
sudo chmod 600 /etc/manila-share-creds
```

**3**. Add the corresponding entry to `/etc/fstab`:

```
//SHARE_EXPORT_IP/share_name  /mnt/manila-share  cifs  credentials=/etc/manila-share-creds,vers=3.0,_netdev  0  0
```

> [!NOTE]
> Replace `SHARE_EXPORT_IP` with the address configured in `manila.backends.lvm.SHARE_EXPORT_IP`, and `share_name` with the actual share name (e.g. `default_share`).

---

## Known issue: LVM Loopback snapshots on Ubuntu Resolute

> [!WARNING]
> **Loopback-backed LVM `direct_io` limitation**
>
> On **Ubuntu Resolute**, creating a share from an LVM snapshot may fail due to a kernel-level limitation affecting `direct_io` on LVM devices backed by a loopback interface. When Manila's LVM driver attempts a direct I/O operation against one of these devices, the underlying kernel rejects or mishandles the request, causing the snapshot-to-share operation to fail.
>
> DeployStack automatically detects the affected Manila LVM driver and applies a patch to `manila/share/drivers/lvm.py`, forcing `use_direct_io=False`.
>
> The workaround is installed as a dedicated systemd service:
>
> ```text
> /usr/local/bin/manila-directio-patcher
> /etc/systemd/system/manila-directio-patcher.service
> /etc/systemd/system/manila-share.service.d/deploystack-directio.conf
> ```
>
> The `manila-directio-patcher.service` runs before `manila-share`. A systemd drop-in adds a `Requires` and `After` dependency to `manila-share`, ensuring that the patcher completes before the Manila service starts.
>
> The patcher is **idempotent**: if `use_direct_io` has already been replaced with `False`, no further modification is performed. This allows the workaround to remain effective across reboots and loopback device reinitialization.
>
> If a Manila package update restores the original `lvm.py`, the patch is automatically reapplied the next time `manila-share` is started.
>
> This issue has not been observed on **Ubuntu Noble**. On Noble, the kernel appears to be more forgiving with `direct_io` requests against loopback-backed LVM devices: rather than failing outright, it transparently falls back to buffered I/O when direct I/O isn't fully supported by the underlying device, allowing the snapshot-to-share operation to complete successfully without patching.
>
> DeployStack only applies the workaround when the affected `use_direct_io=use_direct_io` code path is actually present in the Manila LVM driver. Systems where the affected code path is not present are left unchanged.
>
> The best recommendation for a mini-production lab is to use a physical disk (e.g. `/dev/sdX`) via `storage.PHYSICAL_VOLUME`, which offers full support for `direct_io` and avoids this limitation entirely.

*For issues or contributions, visit the [project repository](https://github.com/St3vSoft/DeployStack).*
