import re

from ...utils.apt.apt import apt_install, apt_update
from ...utils.config.setter import set_conf_option
from ...utils.config.parser import get
from ...utils.core.system_utils import service_exists
from ...utils.core import colors

from ...utils.core.commands import run_command

heat_conf = "/etc/heat/heat.conf"

heat_api_wsgi_conf = "/etc/apache2/sites-enabled/heat-api.conf"
heap_api_cfn_wsgi_conf = "/etc/apache2/sites-enabled/heat-api-cfn.conf"

DEFAULT_API_PORT = 8004
DEFAULT_CFN_API_PORT = 8000

def configure_heat_apache(wsgi_conf_path: str, port : str):

    try:
        with open(wsgi_conf_path, "r") as f:
            content = f.read()

        content = re.sub(
            r"(?m)^Listen\s+\d+\s*$",
            f"Listen {port}",
            content
        )

        content = re.sub(
            r"<VirtualHost\s+\*:\d+>",
            f"<VirtualHost *:{port}>",
            content
        )

        with open(wsgi_conf_path, "w") as f:
            f.write(content)

    except OSError as e:
        print(f"Error configuring Heat Apache: {e}")
        return False

    return True

def install_pkgs():

    if not apt_update() : return False
    print()
    if not apt_install(["heat-api", "heat-api-cfn", "heat-engine"], "Installing Heat Packages...") : return False

    return True

def conf_heat(config):

    print()

    host_ip = get(config, "network.HOST_IP")

    database_password = get(config, "passwords.DATABASE_PASSWORD")
    service_password = get(config, "passwords.SERVICE_PASSWORD")

    rabbitmq_password = get(config, "passwords.RABBITMQ_PASSWORD")

    os_region_name = get(config, "openstack.REGION_NAME")

    cfn_api_port = get(config, "heat.CFN_API_PORT")

    engine_workers = get(config, "heat.ENGINE_WORKERS")

    stack_domain_name = get(config, "heat.STACK_DOMAIN_NAME")
    stack_domain_admin = get(config, "heat.STACK_DOMAIN_ADMIN")
    stack_domain_admin_password = get(config, "heat.STACK_DOMAIN_ADMIN_PASSWORD")

    set_conf_option(heat_conf, "database", "connection", f"mysql+pymysql://heat:{database_password}@{host_ip}/heat")

    set_conf_option(heat_conf, "DEFAULT", "transport_url", f"rabbit://openstack:{rabbitmq_password}@{host_ip}")

    set_conf_option(heat_conf, "DEFAULT", "heat_metadata_server_url", f"http://{host_ip}:{cfn_api_port}")
    set_conf_option(heat_conf, "DEFAULT", "heat_waitcondition_server_url", f"http://{host_ip}:{cfn_api_port}/v1/waitcondition")

    set_conf_option(heat_conf, "DEFAULT", "stack_domain_admin", stack_domain_admin)
    set_conf_option(heat_conf, "DEFAULT", "stack_domain_admin_password", stack_domain_admin_password)
    set_conf_option(heat_conf, "DEFAULT", "stack_user_domain_name", stack_domain_name)
    set_conf_option(heat_conf, "DEFAULT", "deferred_auth_method", "trusts")

    set_conf_option(heat_conf, "DEFAULT", "num_engine_workers", str(engine_workers))

    set_conf_option(heat_conf, "keystone_authtoken", "www_authenticate_uri", f"http://{host_ip}:5000")
    set_conf_option(heat_conf, "keystone_authtoken", "region_name", os_region_name)
    set_conf_option(heat_conf, "keystone_authtoken", "auth_url", f"http://{host_ip}:5000")
    set_conf_option(heat_conf, "keystone_authtoken", "memcached_servers", "127.0.0.1:11211")
    set_conf_option(heat_conf, "keystone_authtoken", "auth_type", "password")
    set_conf_option(heat_conf, "keystone_authtoken", "project_domain_name", "Default")
    set_conf_option(heat_conf, "keystone_authtoken", "user_domain_name", "Default")
    set_conf_option(heat_conf, "keystone_authtoken", "project_name", "service")
    set_conf_option(heat_conf, "keystone_authtoken", "username", "heat")
    set_conf_option(heat_conf, "keystone_authtoken", "password", service_password)

    set_conf_option(heat_conf, "ec2authtoken", "auth_url", f"http://{host_ip}:5000")
    set_conf_option(heat_conf, "ec2authtoken", "auth_type", "password")
    set_conf_option(heat_conf, "ec2authtoken", "project_domain_name", "Default")
    set_conf_option(heat_conf, "ec2authtoken", "user_domain_name", "Default")
    set_conf_option(heat_conf, "ec2authtoken", "project_name", "service")
    set_conf_option(heat_conf, "ec2authtoken", "username", "heat")
    set_conf_option(heat_conf, "ec2authtoken", "password", service_password)

    set_conf_option(heat_conf, "trustee", "auth_type", "password")
    set_conf_option(heat_conf, "trustee", "auth_url", f"http://{host_ip}:5000")
    set_conf_option(heat_conf, "trustee", "username", "heat")
    set_conf_option(heat_conf, "trustee", "password", service_password)
    set_conf_option(heat_conf, "trustee", "user_domain_name", "Default")

    set_conf_option(heat_conf, "clients_keystone", "auth_uri", f"http://{host_ip}:5000")

    heat_db_migration_cmd = ["sudo", "-u", "heat",
            "heat-manage", "db_sync"]

    if not run_command(heat_db_migration_cmd, message="Running Heat DB Migrations...") : return False

    return True

def finalize(config):

    print()

    cfn_api_port = get(config, "heat.CFN_API_PORT")
    api_port = get(config, "heat.API_PORT")

    if api_port != DEFAULT_API_PORT:
        if not configure_heat_apache(heat_api_wsgi_conf, api_port):
            return False

    if cfn_api_port != DEFAULT_CFN_API_PORT:
        if not configure_heat_apache(heap_api_cfn_wsgi_conf, cfn_api_port):
            return False

    services_to_restart = []

    if service_exists("heat-api.service"):
        services_to_restart.append("heat-api")

    if service_exists("heat-api-cfn.service"):
        services_to_restart.append("heat-api-cfn")

    if service_exists("heat-engine.service"):
        services_to_restart.append("heat-engine")

    if not run_command(
        ["systemctl", "restart", "apache2"],
        message="Restarting Apache2..."
    ):
        return False

    if services_to_restart:
        if not run_command(
            ["systemctl", "restart"] + services_to_restart,
            message="Restarting Heat Services..."
        ):
            return False

    return True

def run_setup_heat(config):

    if not install_pkgs(): return False

    if not conf_heat(config) : return False

    if not finalize(config) : return False

    print(f"\n{colors.GREEN}Heat configured successfully!{colors.RESET}\n")
    return True