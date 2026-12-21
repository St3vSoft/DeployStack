import os

from ...utils.config.validator import validate_all
from ...utils.config.parser import parse_config, resolve_vars

from ...utils.core import colors

def init_parser(parser):
    parser.add_argument(
        "config_file",
        nargs="?",
        help="Path to the configuration file to be validated"
    )

    parser.add_argument(
        "-c", "--config-file",
        dest="config_option",
        help="Path to the configuration file to be validated"
    )

def validate_config(parser, args) -> None:

    config_path = args.config_option or args.config_file

    if not config_path:
        parser.error("A configuration file must be specified")
        return

    if not os.path.exists(config_path):
        parser.error(f"The file '{config_path}' doesn't exist")
        return

    config = parse_config(config_path)
    config = resolve_vars(config)

    if validate_all(config):
        print(f"{colors.GREEN}The file '{config_path}' contains no errors{colors.RESET}")
    else:
        print(f"\n{colors.YELLOW}The file '{config_path}' contains errors that need to be corrected.{colors.RESET}")