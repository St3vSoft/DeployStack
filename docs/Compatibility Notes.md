# Compatibility Notes

This page collects **compatibility notes, known issues, and workarounds** identified during OpenStack deployments with DeployStack.

The notes are organized by:

- **OpenStack release** — issues specific to a particular OpenStack release.
- **Distribution / host** — issues related to the operating system, host platform, or specific components.

Each entry describes the **observed symptom**, the **root cause**, the **fix applied or automated by DeployStack**, and any **manual action required**, where applicable.

## When to consult this page

Refer to this page:

- before deploying a new OpenStack environment, to check for known compatibility issues;
- when troubleshooting a deployment failure;
- when upgrading the OpenStack release or the underlying operating system;
- when using a specific host platform or configuration mentioned in the notes.

The relevant sections are also linked from the **Deployment Guide** where a known compatibility issue may affect the deployment.

## OpenStack Releases

### Ubuntu 24.04 Noble — python3-openstackclient Package Compatibility

#### Problem

Ubuntu 24.04 (Noble) provides `python3-openstackclient` through the standard APT repositories. However, the version available in Noble may be older than the version required or recommended for OpenStack 2025.2 (Flamingo) and OpenStack 2026.1 (Gazpacho).

Gazpacho and Flamingo uses a newer OpenStack client stack, including newer versions of:

- `python-openstackclient`
- `cliff`
- `osc-lib`
- `openstacksdk`

As a result, installing `python3-openstackclient` directly from APT may
result in an incompatible set of Python dependencies.

> **Important:** This is not a general incompatibility between Ubuntu 24.04
> and OpenStack 2025.2/2026.1. The issue is specifically related to the versions of
> the OpenStack client and its dependencies provided by the Ubuntu
> repositories.

#### Symptoms

The issue may become visible when running the `openstack` CLI after
installing it from APT.

Typical symptoms include:

- `openstack` failing during startup
- Python import errors involving `cliff`, `osc_lib`, or related libraries
- dependency or version conflicts between `python-openstackclient` and
  `osc-lib`
- commands failing after APT and PyPI versions of the same Python packages
  have been mixed

Depending on the installed versions, errors may look like:

- `ImportError`
- `ModuleNotFoundError`
- `pkg_resources.DistributionNotFound`

#### Root Cause

Installing newer PyPI packages into the system Python alongside the
APT-managed ones can produce an inconsistent dependency tree, because Python
may load related libraries from different locations.

#### DeployStack Fix

DeployStack does not use the Ubuntu-provided `python3-openstackclient`
package. Instead it installs the OpenStack client in a **dedicated Python
virtual environment**, isolated from the system Python:

1. If `python3-openstackclient` is installed from APT, it is removed to avoid
   conflicts.
2. `python3-venv` is installed if missing.
3. A virtual environment is created in `/opt/openstackclient-venv`.
4. `pip` is upgraded inside the venv.
5. `python-openstackclient` is installed in the venv at the version pinned
   for the release (for Gazpacho: `9.0.0`, for Flamingo: `8.0.0`).
6. `/usr/local/bin/openstack` is created as a symlink to
   `/opt/openstackclient-venv/bin/openstack`, so the `openstack` command is
   available system-wide.

```
Ubuntu 24.04
    │
    ├── System Python (untouched)
    │
    └── /opt/openstackclient-venv
            ├── python-openstackclient 8.0.0/9.0.0
            ├── cliff
            ├── osc-lib
            ├── openstacksdk
            └── OpenStack service clients

/usr/local/bin/openstack → /opt/openstackclient-venv/bin/openstack
```

Since the client lives in its own venv, `--break-system-packages` is not
needed and the system Python environment is never modified.

#### Manual Action

No manual action is required when the deployment is performed through
DeployStack.

For troubleshooting, verify that the `openstack` command resolves to the venv:

```bash
which openstack
readlink -f /usr/local/bin/openstack
openstack --version
/opt/openstackclient-venv/bin/pip show python-openstackclient
/opt/openstackclient-venv/bin/pip list | grep -E 'cliff|osc-lib|openstacksdk'
```

Check that the conflicting APT package is not installed:

```bash
dpkg -l | grep -E 'python3-(openstackclient|cliff|osc-lib|openstacksdk)'
```

#### Compatibility Summary

| Component | Ubuntu 24.04 / Noble | OpenStack 2025.2 / Flamingo | OpenStack 2026.1 / Gazpacho | Result |
|---|---|---|---|---|
| `python-openstackclient` | Older distribution version | Newer release required | Newer release required | Version mismatch |
| `cliff` | Distribution version | Newer version required | Newer version required | Potential incompatibility |
| `osc-lib` | Distribution version | Newer version/API may be required | Newer version/API may be required | Potential incompatibility |
| `openstacksdk` | Distribution version | Newer version required | Newer version required | Potential incompatibility |
| Ubuntu 24.04 | Supported | Supported | Supported | Compatible |
| DeployStack | Dedicated venv in `/opt/openstackclient-venv` | Flamingo requirements | Gazpacho requirements | Compatible |

#### References

- Ubuntu 24.04 Noble python3-openstackclient package
- OpenStack 2025.2 (Flamingo) / 2026.1 (Gazpacho) release information
- python-openstackclient release information
- Launchpad issue related to python-openstackclient and osc-lib

### Ubuntu 24.04 Noble — OpenStack Flamingo WSGI Configuration Compatibility

 #### Problem

 Ubuntu 24.04 (Noble) supports OpenStack 2025.2 (Flamingo) through the Ubuntu Cloud Archive. However, some Flamingo packages may contain Apache WSGI configurations that reference WSGI scripts which are no longer provided at the expected path.

 For example, the Keystone Apache configuration may reference:

```
WSGIScriptAlias / /usr/bin/keystone-wsgi-public
```

 while the installed Keystone package provides the WSGI application at:

```
/usr/lib/python3/dist-packages/keystone/wsgi/api.py
```

 As a result, the Keystone API endpoint may fail to start correctly when Apache attempts to load the non-existent WSGI script.

 > **Important:** This is not a general incompatibility between Ubuntu 24.04\
>  and OpenStack 2025.2 (Flamingo). The issue is specifically related to\
>  the WSGI entry point and Apache configuration provided by the affected\
>  package.

 #### Symptoms

 The issue becomes visible when Apache attempts to start or load the Keystone\
 WSGI application.

 Typical symptoms include:

 - Keystone API endpoint not being available
- Apache failing to load the Keystone WSGI application
- errors referring to `/usr/bin/keystone-wsgi-public`
- `File does not exist` or `Permission denied` errors in the Apache logs
- Keystone requests failing because the API endpoint is not active

 The Apache error log may contain errors related to the WSGI script or access\
 to the Keystone WSGI module.

 #### Root Cause

 The Flamingo Keystone package uses the Python module-based WSGI application:

```
/usr/lib/python3/dist-packages/keystone/wsgi/api.py
```

 while the Apache configuration may still reference the legacy WSGI script:

```
/usr/bin/keystone-wsgi-public
```

 In addition, Apache must explicitly be granted access to the directory\
 containing the WSGI application:

```
<Directory /usr/lib/python3/dist-packages/keystone/wsgi>
    Require all granted
</Directory>
```

 Without this directory permission, Apache may report a `Permission denied`\
 error even when the correct WSGI application path is configured.

 #### DeployStack Fix

 DeployStack automatically checks and patches the Keystone Apache WSGI\
 configuration when the affected configuration is detected.

 The following configuration is used:

```
WSGIScriptAlias / /usr/lib/python3/dist-packages/keystone/wsgi/api.py

<Directory /usr/lib/python3/dist-packages/keystone/wsgi>
    Require all granted
</Directory>
```

 The patch is **idempotent**:

 1. If `WSGIScriptAlias` still points to `/usr/bin/keystone-wsgi-public`,\
    it is replaced with the installed module-based WSGI application.
2. If the required `<Directory>` configuration is missing, it is added.
3. If the configuration is already correct, no changes are made.

 This allows DeployStack to work with both the affected package version and\
 future package versions where the configuration may already be corrected.

 #### Manual Action

 No manual action is required when the deployment is performed through\
 DeployStack.

 For troubleshooting, verify the installed WSGI application:

```
ls -l /usr/lib/python3/dist-packages/keystone/wsgi/api.py
```

 Check the Apache configuration:

```
grep -E 'WSGIScriptAlias|keystone/wsgi|Require all granted' \
    /etc/apache2/sites-enabled/keystone.conf
```

 The expected configuration is:

```
WSGIScriptAlias / /usr/lib/python3/dist-packages/keystone/wsgi/api.py

<Directory /usr/lib/python3/dist-packages/keystone/wsgi>
    Require all granted
</Directory>
```

 Then verify the Apache configuration:

```
apachectl configtest
systemctl status apache2
```

 The Keystone API endpoint can then be tested with:

```
openstack endpoint list
```

 #### Compatibility Summary

 | Component | Ubuntu 24.04 / Noble | OpenStack 2025.2 / Flamingo | Result |
| --- | --- | --- | --- |
| Keystone WSGI application | Package-provided module | `/keystone/wsgi/api.py` | Compatible |
| Apache WSGI configuration | May reference legacy script | Module-based WSGI application | Potential configuration mismatch |
| `/usr/bin/keystone-wsgi-public` | May not be provided | Legacy entry point | Potential incompatibility |
| Apache access to Keystone WSGI directory | Requires explicit permission | `<Directory> Require all granted` | Required |
| Ubuntu 24.04 | Supported | Supported through UCA | Compatible |
| DeployStack | Automatic WSGI configuration patch | Flamingo requirements | Compatible |

#### References

 - Ubuntu Cloud Archive documentation
- OpenStack 2025.2 (Flamingo) release information
- Keystone WSGI configuration and packaging
- Launchpad issue related to the removal of the `keystone-wsgi-public`\
   entry point

## Distribution / Host

### Ubuntu 26.04 Resolute

### OpenStack 2026.1 Gazpacho on Ubuntu 26.04 Resolute

> **Compatibility note:** The issues documented in this section affect the
> **Ubuntu Cloud Archive packages for OpenStack 2026.1 (Gazpacho) on Ubuntu
> 26.04 Resolute**. They are not known to affect OpenStack 2026.2 (Hibiscus)
> when deployed from the `resolute-updates/hibiscus` Ubuntu Cloud Archive
> pocket.
>
> DeployStack applies the workarounds described below only when deploying
> Gazpacho on Resolute. Deployments using Hibiscus should follow the standard
> configuration without these Gazpacho-specific workarounds, provided
> compatibility has been verified against the installed package versions.
>
> **Recommendation:** For new deployments on Ubuntu 26.04 Resolute, prefer
> OpenStack 2026.2 (Hibiscus) when it meets your requirements, rather than
> adopting Gazpacho and its release-specific workarounds.

#### `nova-novncproxy` failure — Python 3.14 / eventlet incompatibility

**Problem**

Ubuntu 26.04 (Resolute) ships Python 3.14 as the system interpreter. The
`nova-novncproxy` service depends on `eventlet` for its cooperative
networking model, and the version of `eventlet` currently available is not
fully compatible with Python 3.14's runtime changes.

**Symptoms**

- `nova-novncproxy` fails to start or crashes shortly after startup;
- errors originating from `eventlet`'s monkey-patching or greenthread layer
  when running under Python 3.14;
- noVNC console access from Horizon fails even though other Nova services
  are healthy.

**Root Cause**

`eventlet` has not yet fully caught up with the internal changes introduced
in Python 3.14, causing incompatibilities in code paths used by
`nova-novncproxy`. Additionally, newer versions of `cryptography` pull in
build/runtime behavior that conflicts with this same environment.

**DeployStack Fix**

DeployStack isolates `nova-novncproxy` in a dedicated Python 3.12 virtual
environment rather than running it against the system Python 3.14
interpreter, and pins `cryptography<43.0` inside that environment to avoid
the conflicting dependency chain.

```
Ubuntu 26.04 (system Python 3.14)
    │
    └── nova-novncproxy venv (Python 3.12)
            ├── eventlet (compatible)
            └── cryptography<43.0
```

**Manual Action**

None required during a DeployStack-managed deployment. For manual
troubleshooting, confirm which interpreter `nova-novncproxy` is actually
running under and check the pinned `cryptography` version inside the venv.

**Status on Ubuntu 26.10**

Not affected. The `eventlet` version shipped in 26.10 is compatible with
the system Python, so `nova-novncproxy` runs natively and the dedicated
Python 3.12 virtual environment and the `cryptography<43.0` pin are not
used.

---

#### Missing `network-vif-plugged` event — `neutron-api` `ProtectProc` hardening

**Problem**

On Ubuntu 26.04, instances can become stuck in a spawning state because the
`network-vif-plugged` event never reaches Nova.

**Symptoms**

- VM instances stuck in `spawning` / `Build` state;
- `VirtualInterfaceCreateException` in Nova logs;
- no corresponding `network-vif-plugged` event recorded despite the port
  being bound on the Neutron side.

**Root Cause**

The `neutron-api` systemd unit on Resolute has `ProtectProc` hardening
enabled, which restricts access to `/proc`. This blocks the mechanism
Neutron uses to notify Nova that a virtual interface has been plugged,
so the event is never emitted/received.

**OpenStack Gazpacho 2026.1** handles the Neutron API service differently than previous releases, running `neutron-server` as Apache2's WSGI, and `neutron-periodic-workers.service`, `neutron-rpc-server.service` as separate units - another point of divergence to check for when diagnosing event-related issues in this release.

**DeployStack Fix**

DeployStack applies a systemd override to the `neutron-api` unit to relax
the `ProtectProc` restriction, restoring the `/proc` access Neutron needs to
deliver `network-vif-plugged` events to Nova correctly.

**Manual Action**

None required during a DeployStack-managed deployment. If diagnosing
manually, check both `neutron-api.service` and `neutron-rpc-server.service`
status, and inspect the systemd unit's hardening settings (`ProtectProc`,
related `Protect*` directives).

**Status on Ubuntu 26.10**

Not affected. The `neutron-api` unit no longer blocks the `/proc` access
needed to deliver `network-vif-plugged` events, so the systemd override is
not applied.

---

### Ubuntu 26.10

No known compatibility issues at the time of writing. The workarounds
required on Ubuntu 26.04 Resolute (`nova-novncproxy` / Python 3.14 and
`eventlet`, `neutron-api` `ProtectProc` hardening) are **not required**.

**Recommended for new deployments.** If you are planning a new OpenStack
environment, use Ubuntu 26.10 to avoid the 26.04-specific workarounds.

---

### Debian 12

#### Horizon secret key — `fasteners` `makedirs` bug

**Problem**

Horizon fails around the generation/storage of its secret key when deployed
on Debian 12.

**Symptoms**

- Horizon fails to start or errors during secret key handling;
- failure traced to a directory-creation step in the `fasteners` library.

**Root Cause**

The version of `fasteners` involved does not pass `exist_ok=True` when
calling `makedirs`, so it raises an error if the target directory already
exists — a condition that Horizon's secret key handling on Debian 12 can
trigger.

**DeployStack Fix**

DeployStack works around the missing `exist_ok=True` behavior as part of its
Horizon setup on Debian 12, so the secret key directory is created without
triggering the `fasteners` failure.

**Manual Action**

None required during a DeployStack-managed deployment. For manual
troubleshooting, check the Horizon secret key directory path and whether it
pre-exists before `fasteners` attempts to create it.

## Entry Structure

Each compatibility note follows the same structure where applicable:

**Observed symptom → root cause → fix applied or automated by DeployStack → manual action required**

This structure makes it easier to determine whether an issue is already handled automatically by DeployStack or whether additional manual intervention is required.