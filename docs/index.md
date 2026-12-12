# DeployStack

![DeployStack Banner](deploystack_banner.png)

<p align="center">
  <img src="https://img.shields.io/badge/OS-Debian_%7C_Ubuntu-blueviolet?style=for-the-badge&logo=debian" alt="OS Support">
  <img src="https://img.shields.io/badge/Architecture-100%25_Bare--Metal-success?style=for-the-badge" alt="Bare Metal">
  <img src="https://img.shields.io/badge/Deploy-Zero--Touch-orange?style=for-the-badge" alt="Zero Touch">
  <img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License">
</p>

Welcome to the **DeployStack** wiki!
 
> **Pure bare-metal OpenStack on Debian & Ubuntu. No Snaps, no containers, no friction.**

DeployStack is a single-node, zero-touch orchestrator designed for system engineers who want a fast, deterministic, and 100% native OpenStack installation.

---

### Why DeployStack?

* **Zero Abstractions:** Forget MicroStack or Kolla. DeployStack installs native packages directly on the OS.
* **Bleeding-Edge on LTS:** Effortlessly run modern OpenStack releases (like Gazpacho) on Ubuntu LTS with built-in hotpatching.
* **Full-Stack Out of the Box:** Pre-configured Nova Compute, OVN Virtual Networking, and Cinder/Manila LVM storage.
* **Idempotent CLI:** Run `deploystack deploy` anytime — it checks state before touching resources.

 
It represents an evolution of the previous utility, which was entirely written in shell script and positioned as a lightweight alternative to Devstack. While the old version exposed most service configurations in a "dirty" but transparent way, DeployStack focuses on **automation, clarity, and flexibility**, making it easier to deploy and manage OpenStack components without diving into low-level configuration files.
 
---
 
## Key Features
 
- **All-in-One Deployment**: Automatically generates configuration and installs services like Nova, Neutron, Cinder, and optionally Horizon.
- **Configurable Components**: Users can select which services to install and customize network drivers, LVM sizes, and other parameters.
- **Secure Access**: Automatic generation of SSH keys or user/password configurations via cloud-init for Linux and Windows images.
- **Floating IP Management**: Automatically allocates and attaches floating IPs to launched instances.
- **Extensible and Transparent**: Written in Python with modular scripts, making it easier to extend or adapt to specific use cases.
- **Safe Testing Environment**: Perfect for local experimentation, testing automation scripts, or CI/CD pipelines without risking a production system.
---
 
## System Requirements
 
### Minimum Requirements (Single Node Test/Dev Environment)
 
| Component | Requirement |
|---|---|
| CPU | 4 cores |
| RAM | 8 GB |
| Disk | 20 GB free space |
| OS | Debian-based system (Debian 11+, Ubuntu 22.04+) |
| Python | 3.10+ |
 
### Recommended Requirements (Smooth Operation)
 
| Component | Requirement |
|---|---|
| CPU | 8 cores or more |
| RAM | 16 GB or more |
| Disk | 100 GB free space or more |
| Network | Bridge or NAT network access |
 