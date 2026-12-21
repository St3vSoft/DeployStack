import os

from ...utils.config.validator import validate_all
from ...utils.config.parser import parse_config, resolve_vars

from ...utils.core import colors

def init_parser(parser):
    parser.add_argument("config_file", "-c", "--config-file", dest="config", help="Path to the configuration file to be validated")

def validate_config(parser, args) -> None:

    if not os.path.exists(args.config):
        parser.error(f"The file '{args.config}' doesn't exists")
        return

    config = parse_config(args.config)
    config = resolve_vars(config)

    if validate_all(config):
        print(f"\n{colors.GREEN}The file '{args.config}' contains no errors{colors.RESET}")
    else:
        print(f"\n{colors.RED}The file '{args.config}' contains errors that need to be corrected.{colors.RESET}")
    