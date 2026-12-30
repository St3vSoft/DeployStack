# DeployStack — CLI Reference

Welcome to the **DeployStack** wiki. This page documents all available CLI commands, their arguments, and usage examples.

---

## Table of Contents

- [deploy](#deploy)
- [validate](#validate)
- [generate-config](#generate-config)
- [launch](#launch)
- [image upload](#image-upload)
- [image remove](#image-remove)
- [volume create](#volume-create)
- [volume attach](#volume-attach)
- [volume detach](#volume-detach)
- [volume remove](#volume-remove)
- [volume reset](#volume-reset)

---

## `deploy`

Starts the full OpenStack deployment on the current node.

**Syntax:**

```bash
deploystack deploy [options]
```

### Arguments

#### Deployment Options

| Argument | Default | Description |
|----------|----------|-------------|
| `--allinone`, `-aio`  | — | Automatically generates a configuration on the system and starts the deployment immediately. *(mutually exclusive with `--config-file`)* |
| `--config-file <path-to-file>`, `-c <path-to-file>`  | — | Starts the deployment from an existing configuration file. *(mutually exclusive with `--allinone`)* |
| `--generate-only` | — | Generates only the precompiled configuration file, without starting the deployment. |

#### General Options

| Argument | Default | Description |
|----------|----------|-------------|
| `--install-horizon {yes,no}` | `yes` | Installs the Horizon service (Dashboard). |
| `--neutron-driver {ovs,ovn}` | `ovs` | Network driver to use for Neutron. |
| `--os-release <release-openstack>` | `caracal` | OpenStack release to install. |
| `--os-management-interface <iface>` | — | Overrides the management network interface used by OpenStack services (e.g., `eth0`, `ens18`). |
| `--os-management-gateway <ip>` | — | Overrides the management gateway used by OpenStack services. *(mutually exclusive with `--default-gateway`)* |
| `--default-gateway <ip>` | — | Default network gateway used by the OpenStack host for outbound traffic. *(mutually exclusive with `--os-management-gateway`)* |

> [!IMPORTANT]
> When you override `--os-management-interface`, DeployStack can no longer reliably and automatically detect the correct gateway for that interface: a host has only one default gateway, which is not necessarily tied to the specified interface. In that case, you must explicitly pass `--os-management-gateway` in a dual-NIC configuration.

#### Cinder Options

| Argument | Default | Description |
|-----------|----------|-------------|
| `--install-cinder {yes,no}` | `yes` | Installs the Cinder service (Block Storage). |
| `--cinder-enabled-backends {lvm,nfs}` | `lvm` | One or more Cinder volume backends to enable |
| `--enable-nfs-snapshots {yes,no}` | `no` | Enable or disable snapshot support for the Cinder NFS driver. (yes/no) |
| `--cinder-physical-volume <device>` | — | Physical volume to use for Cinder (e.g., `/dev/sdb`). |
| `--cinder-lvm-image-size-in-gb <size>` | `5` | Size of the LVM image for Cinder in GB. |
| `--cinder-volume-group <volume-group>` | `cinder-volumes` | Name of the LVM volume group. |

#### Manila Options

| Argument | Default | Description |
|-----------|-----------|------------|
| `--install-manila {yes,no}` | `no` | Installs the Manila (Shared Filesystems) service. |
| `--manila-backend {generic,lvm}` | `lvm` | Backend used by Manila to manage shares. |
| `--manila-share-protocols {nfs,cifs} [...]` | `nfs` | One or more sharing protocols supported by Manila. |
| `--manila-lvm-physical-volume <device>` | — | Physical volume to use for Manila LVM (e.g., `/dev/sdc`). *(mutually exclusive with `--manila-lvm-image-size-in-gb`)* |
| `--manila-lvm-image-size-in-gb <size>` | `5` | Size of the Manila LVM image in GB. *(mutually exclusive with `--manila-lvm-physical-volume`)* |
| `--manila-service-instance-auth-method` | `ssh_key` | Authentication method for Manila service instances (choices: password, ssh_key; default: ssh_key; *Generic backend only*) |

#### Cinder Backup Options

| Argument | Default | Description |
|-----------|-----------|------------|
| `--install-cinder-backup {yes,no}` | `no` | Choose whether to enable the Cinder Backup service (yes/no) |
| `--cinder-backup-driver {posix,nfs}` | `posix` | Cinder backup driver to use (posix, nfs) |
| `--compression-algorithm {zlib,bz2,zstd,none}` | - | One or more sharing protocols supported by Manila. |
| `--backup-file-size-in-bytes <size>` | `1999994880` | Maximum size of each backup file in bytes |
| `--backup-sha-block-size-in-bytes <size>` | `32768` | Block size in bytes used for SHA checksum calculation |
| `--backup-workers <workers>` | `1` | Number of concurrent backup operations |

#### Heat Options

| Argument | Default | Description |
|-----------|----------|-------------|
| `--install-heat {yes,no}` | `no` | Installs the Heat service (Orchestration). |
| `--heat-dashboard {yes,no}` | `yes` | Installs the Heat dashboard integration for Horizon. |
| `--heat-api-port <port>` | `8004` | Port used by the Heat Orchestration API. |
| `--heat-cfn-api-port <port>` | `8000` | Port used by the Heat CloudFormation API. |
| `--heat-engine-workers <number>` | `2` | Number of Heat engine worker processes. |
| `--heat-stack-domain-name <domain>` | `heat` | Keystone domain used for Heat stack users. |
| `--heat-stack-domain-admin <username>` | `heat_domain_admin` | Username of the administrator managing the Heat stack domain. |
| `--heat-stack-domain-admin-password <password>` | *(auto-generated)* | Password for the Heat stack domain administrator. |
| `--heat-stack-owner-role <role>` | `heat_stack_owner` | Role assigned to users who own and manage Heat stacks. |
| `--heat-stack-user-role <role>` | `heat_stack_user` | Role assigned to users created by Heat. |

#### Nova Compute Options

| Argument | Default | Description |
|-----------|----------|-------------|
| `--virt-type <virt-type>` | `kvm` | Virtualization type. Use kvm on bare metal, qemu inside a virtual machine (nested virtualization). |
| `--cpu-allocation-ratio <cpu-ratio>` | `1.5` | Overcommit ratio for vCPUs (e.g. 4.0 means 4 vCPUs per physical core). |
| `--ram-allocation-ratio <ram-ratio>` | `1.5` | Overcommit ratio for RAM. |
| `--disk-allocation-ratio <disk-ratio>` | `1.5` | Overcommit ratio for disk. |
| `--allow-resize-to-same-host {yes,no}` | `no` | Allow resize operations to be performed on the same compute host. |

> [!NOTE]
> `-c`, `--config-file` and `aio`, `--allinone` are mutually exclusive, and one of them is **mandatory**.

### Examples

Generate a precompiled configuration file without starting the deployment:

```bash
deploystack deploy --allinone --generate-only
```

Later start the deployment using the generated file:

```bash
deploystack deploy --config-file openstack-config-xxxx.yaml
```

### Manila Examples

All-in-one deployment with Manila enabled on LVM backend and CIFS protocol:

```bash
deploystack deploy --allinone --install-manila yes --manila-backend lvm --manila-share-protocols cifs --manila-lvm-physical-volume /dev/sdc
```

All-in-one deployment with Manila enabled on DHSS Generic backend and CIFS protocol:

```bash
deploystack deploy --allinone --install-manila yes --manila-backend generic --manila-share-protocols nfs cifs --generate-only
```

> [!NOTE]
> Protocols are space-separated (e.g. `nfs cifs`) — **not** comma-separated.
>
> **Here is a practical example:**
> ```bash
> deploystack deploy --allinone --install-manila yes --manila-backend lvm --manila-share-protocols nfs cifs --manila-lvm-physical-volume /dev/sdc
> ```

---

## `validate`

Validates a YAML configuration file without starting or modifying a deployment.

**Syntax:**

```bash
deploystack validate FILE_PATH
```

Alternatively, you can specify the configuration file using `-c` or `--config-file`:

```bash
deploystack validate --config-file FILE_PATH
```

Examples

```bash
deploystack validate ~/openstack-config.yaml
```

```bash
deploystack validate -c ~/openstack-config.yaml
```

**Behavior**

- Checks whether the specified configuration file exists.
- Parses the YAML configuration file.
- Resolves configuration variables.
- Validates the configuration against the expected schema.
- Reports whether the configuration contains errors.

> [!NOTE] 
> validate only checks the configuration file. It does not execute, start, or modify a deployment.

---

## `launch`

Quickly launches an OpenStack instance using the default image, flavor, and network.

**Syntax:**

```bash
deploystack launch [options]
```

### Arguments

| Argument | Default | Description |
|---|---|---|
| `--name <name>` | *(auto-generated)* | Name of the instance. |
| `--image <image>` | `cirros` | Image to use. |
| `--flavor <flavor>` | `m1.tiny` | Flavor to use. |
| `--keypair <keypair>` | *(auto-generated)* | SSH key to log into the instance. Leave empty to let the utility generate a new keypair automatically. |
| `--password <password>` | — | Password for the administrator user (for compatible Linux/Windows images only). |
| `--network <network>` | `internal` | The main network that will be connected to the instance |
| `--timeout <seconds>`                  | `100`              | Maximum time to wait for the instance to become active.  (Useful for large images)       |

### Volume Options

These options require the Cinder service to be installed and available.

| Argument | Default | Description |
|---|---|---|
| `--boot-from-volume` | `False` | Boot the instance from a Cinder volume created from the specified image instead of using a local root disk. |
| `--volume-size-in-gb <size>` | Flavor's root disk size | Size of the root volume in GB. Requires `--boot-from-volume`. |
| `--keep-on-termination` | `False` | Keep the root volume when the instance is deleted. Requires `--boot-from-volume`. |

### Example

```bash
deploystack launch --name test-instance --password MySecret123
```

---

## `image upload`

Upload a new Linux cloud image from the web to OpenStack distribution.

**Syntax:**

```bash
deploystack image upload [options]
```

### Arguments

| Argument                               | Default            | Description                                                  |
| -------------------------------------- | ------------------ | ------------------------------------------------------------ |
| `--os <os>`                            | —                  | Operating system of the image (ubuntu, centos, debian, etc.) |
| `--image-name <name>`                  | *(auto-generated)* | Name to assign to the uploaded image.                        |
| `--version <version>`                  | —                  | OS version of the image.                                     |
| `--visibility {public,private,shared}` | `public`          | Visibility of the image in Glance.                           |
| `--output-dir <path>`                  | `/tmp`             | Directory where the image will be temporarily downloaded.    |
| `--keep`                               | `no`               | Keep the downloaded image file after upload.                 |
| `--arch <arch>`                        | `amd64`           | Architecture of the image.                                   |
| `--timeout <seconds>`                  | `300`              | Maximum time to wait for the image to become active.         |

### Example

Upload an Ubuntu Noble image with default settings:

```bash
deploystack image upload --os ubuntu --version noble
```

Upload with a custom name and shared visibility:

```bash
deploystack image upload --os ubuntu --version noble --image-name "Ubuntu Noble" --visibility shared
```

> [!NOTE]
> If `--image-name` is not provided, DeployStack generates a name based on OS, version, and architecture.

---

## `image remove`

Removes an image from the current OpenStack deployment.

**Syntax:**

```bash
deploystack image remove --image <image> [--timeout <timeout>]
```

### Arguments

| Argument       | Default | Description                              |
| -------------- | ------- | ---------------------------------------- |
| `--image <image>` | —       | Name or ID of the image to remove from Glance. |
| `--timeout <seconds>`                  | `300`              | Maximum time to wait to check if the image has been deleted in OpenStack (default: 300s)         |


### Example

Remove an image named `ubuntu-jammy-amd64`:

```bash
deploystack image remove ubuntu-jammy-amd64
```

> [!WARNING]
> This operation permanently deletes the image from OpenStack. Ensure no running instances rely on this image.

---

## `volume create`

Create a new volume in the OpenStack distribution

**Syntax:**

```bash
deploystack volume create --name <name> --size <size-in-gb> [--is-bootable] [--image <image>] [--backup <backup>] [--snapshot <snapshot>]
```

### Arguments

| Argument              | Default            | Description                                                                              |
| --------------------- | ------------------ | ---------------------------------------------------------------------------------------- |
| `--image <image>`     | *(auto-generated)* | The name of the volume to create                                                         |
| `--size <size-in-gb>` | `5`                | The size of the volume in GB (default: 5 GB)                                             |
| `--is-bootable`       | -                  | Mark the volume as bootable. Use this flag if the volume should be usable as a boot disk |
| `--image`             | -                  | Optional Glance image ID or name to create the volume from                               |
| `--backup`            | -                  | Optional Cinder Volume Backup ID or name to create the volume from                       |
| `--snapshot`          | -                  | Optional Cinder Volume Snapshot ID or name to create the volume from                     |
| `--timeout`                      | `300`                    | Maximum time in seconds to wait for the volume to become available in OpenStack (default: 300s)                                                                                        |


### Example

Create an empty volume:

```bash
deploystack volume create --name volume-test --size 5
```

---


## `volume attach`

Attach the volume to a specific instance

**Syntax:**

```bash
deploystack volume attach --volume <volume> --instance <instance>
```

### Arguments

| Argument       | Default | Description                              |
| -------------- | ------- | ---------------------------------------- |
| `--volume <volume>` | -       | ID or name of the volume to attach |
| `--instance <instance>` | -       | ID or name of the instance to attach the volume to |

### Example

Attach a specific volume to an instance:

```bash
deploystack volume attach --volume volume-test --instance windows-server-2016
```

---

## `volume detach`

Detaches a volume from an instance

**Syntax:**

```bash
deploystack volume detach --volume <volume> --instance <instance>
```

### Arguments

| Argument | Default | Description |
|---|---|---|
| `--volume <volume>` | — | ID or name of the volume to detach |
| `--instance <instance>` | — | ID or name of the instance to detach the volume from |


### Example

```bash
deploystack volume detach --volume volume-test --instance windows-server-2016
```

---

## `volume remove`

Removes a volume from the current OpenStack deployment.

**Syntax:**

```bash
deploystack volume remove --volume <volume> [--timeout <timeout>]
```

### Arguments

| Argument              | Default | Description                                                                               |
| --------------------- | ------- | ----------------------------------------------------------------------------------------- |
| `--volume <volume>`   | —       | Volume Name or ID                                                                         |
| `--timeout <seconds>` | `300`   | Maximum time to wait to check if the volume has been deleted in OpenStack (default: 300s) |

### Example

Remove a volume named `test-volume`:

```bash
deploystack volume remove --volume test-volume
```

> [!WARNING]
> This operation permanently deletes the volume from OpenStack, ensure no running instances are attached to this volume before proceeding.

---

## `volume reset`

Reset the state of a volume that has become inconsistent

**Syntax:**

```bash
deploystack volume reset --volume <volume> [--force]
```

### Arguments

| Argument              | Default | Description                                                                               |
| --------------------- | ------- | ----------------------------------------------------------------------------------------- |
| `--volume <volume>`   | —       | Volume Name or ID                                                                         |
| `--force`   | —       | Skip safety checks and force the volume status reset                                                                        |

### Example

Reset a volume state named `test-volume`:

```bash
deploystack volume reset --volume test-volume
```

> [!WARNING]
> Use `--force` only in special recovery scenarios, for example when an instance has already been deleted but the volume still has ghost attachments and remains marked as `in-use`.
>
> Never use `--force` if the volume is actively attached to a running instance, as this may cause data corruption or inconsistent states.

---

*For issues or contributions, visit the [project repository](https://github.com/St3vSoft/DeployStack).*