import ipaddress

def validate_general_args(parser, args): 
    if args.os_management_gateway is not None:
            try:
                ipaddress.ip_address(args.os_management_gateway)
            except ValueError:
                parser.error(
                    "--os-management-gateway must be a valid IP address"
                )
    
    if args.default_gateway is not None:
        try:
            ipaddress.ip_address(args.default_gateway)
        except ValueError:
            parser.error(
                "--default-gateway must be a valid IP address"
            )

def validate_cinder_args(parser, args):
    # Cinder
    if args.enable_nfs_snapshots == "yes":
        if args.install_cinder != "yes":
            parser.error(
                "--enable-nfs-snapshots requires --install-cinder yes"
            )

        if (
            not args.cinder_enabled_backends
            or "nfs" not in args.cinder_enabled_backends
        ):
            parser.error(
                "--enable-nfs-snapshots requires 'nfs' "
                "in --cinder-enabled-backends"
            )

    # Cinder LVM
    if (
        args.cinder_lvm_image_size_in_gb is not None
        and args.cinder_lvm_image_size_in_gb <= 0
    ):
        parser.error(
            "--cinder-lvm-image-size-in-gb must be greater than 0"
        )

    # Cinder backup
    backup_arguments = [
        args.cinder_backup_driver is not None,
        args.compression_algorithm is not None,
        args.backup_file_size_in_bytes is not None,
        args.backup_sha_block_size_in_bytes is not None,
        args.backup_workers is not None,
    ]

    if args.enable_cinder_backup != "yes" and any(backup_arguments):
        parser.error(
            "Cinder backup options require --enable-cinder-backup yes"
        )

    if (
        args.enable_cinder_backup == "yes"
        and args.install_cinder != "yes"
    ):
        parser.error(
            "--enable-cinder-backup yes requires --install-cinder yes"
        )

def validate_manila_args(parser, args):
     # Manila
    manila_lvm_arguments = [
        args.manila_lvm_physical_volume is not None,
        args.manila_lvm_image_size_in_gb is not None,
        args.manila_volume_group is not None,
    ]

    if args.install_manila != "yes" and any(manila_lvm_arguments):
        parser.error(
            "Manila options require --install-manila yes"
        )

    if (
        args.install_manila == "yes"
        and args.manila_backend == "generic"
        and any(manila_lvm_arguments)
    ):
        parser.error(
            "Manila LVM options cannot be used with "
            "--manila-backend generic"
        )

    if (
        args.manila_lvm_image_size_in_gb is not None
        and args.manila_lvm_image_size_in_gb <= 0
    ):
        parser.error(
            "--manila-lvm-image-size-in-gb must be greater than 0"
        )

    if (
        args.manila_share_protocols is not None
        and args.install_manila != "yes"
    ):
        parser.error(
            "--manila-share-protocols requires --install-manila yes"
        )

    if (
        args.manila_service_instance_auth_method is not None
        and args.manila_backend != "generic"
    ):
        parser.error(
            "--manila-service-instance-auth-method requires "
            "--manila-backend generic"
        )
    
def validate_heat_args(parser, args):

    heat_arguments = [
        args.heat_dashboard is not None,
        args.heat_api_port is not None,
        args.heat_cfn_api_port is not None,
        args.heat_engine_workers is not None,
        args.heat_stack_domain_name is not None,
        args.heat_stack_domain_admin is not None,
        args.heat_stack_domain_admin_password is not None,
        args.heat_stack_owner_role is not None,
        args.heat_stack_user_role is not None,
    ]

    if args.install_heat != "yes" and any(heat_arguments):
        parser.error(
            "Heat options require --install-heat yes"
        )

    if args.heat_dashboard == "yes" and args.install_heat != "yes":
        parser.error(
            "--heat-dashboard yes requires --install-heat yes"
        )

    # Validate ports only when Heat is enabled
    if args.install_heat == "yes":

        if args.heat_api_port is not None:
            if not 1 <= args.heat_api_port <= 65535:
                parser.error(
                    "--heat-api-port must be between 1 and 65535"
                )

        if args.heat_cfn_api_port is not None:
            if not 1 <= args.heat_cfn_api_port <= 65535:
                parser.error(
                    "--heat-cfn-api-port must be between 1 and 65535"
                )

        if (
            args.heat_api_port is not None
            and args.heat_cfn_api_port is not None
            and args.heat_api_port == args.heat_cfn_api_port
        ):
            parser.error(
                "--heat-api-port and --heat-cfn-api-port must be different"
            )

        if (
            args.heat_engine_workers is not None
            and args.heat_engine_workers <= 0
        ):
            parser.error(
                "--heat-engine-workers must be greater than 0"
            )

        if (
            args.heat_stack_domain_admin_password is not None
            and not args.heat_stack_domain_admin_password
        ):
            parser.error(
                "--heat-stack-domain-admin-password cannot be empty"
            )

def validate_deploy_args(parser, args):
    validate_general_args(parser, args)
    validate_cinder_args(parser, args)
    validate_manila_args(parser, args)
    validate_heat_args(parser, args)
   
  