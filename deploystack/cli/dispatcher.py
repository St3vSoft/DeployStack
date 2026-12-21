
from ..cmds.deploy.main import deploy as run_deploy
from ..cmds.validate import validate_config as run_validate_config
from ..cmds.launch.main import launch as run_launch
from ..cmds.generate_config import generate_config as run_generate_config
from ..cmds.image import images as run_images
from ..cmds.volumes import volumes as run_volumes

def dispatch_command(command, parser, args):
    match command:
        case "deploy":
            run_deploy(parser, args)
        case "validate":
            run_validate_config(parser, args)
        case "launch":
            run_launch(parser, args)
        case "generate-config":
            run_generate_config(parser, args)
        case "image":
            run_images(parser, args)
        case "volume":
            run_volumes(parser, args)
