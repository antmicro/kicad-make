import argparse
import logging
import sys

from common.kicad_project import KicadProject
from askiff.board import Board
from pathlib import Path

from askiff.board import LayerCopper

log = logging.getLogger(__name__)


def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("set-stackup", help="Set board stackup from template.")
    parser.add_argument(
        "stackup_template_name",
        action="store",
        nargs="?",
        help=(
            "Name of the stackup template. The default templates directory is: "
            "$XDG_CONFIG_HOME/kmake/templates/stackup"
        ),
    )
    parser.add_argument(
        "-l",
        "--list",
        action="store_true",
        help="List available stackup templates",
    )

    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Force all layers overwrite - will replace also non-copper layers (User.x etc)",
    )

    parser.set_defaults(func=run)


def get_stackup(project_path: Path) -> Board:
    """Read stackup from KiCad project.

    Args:
        project_path: Directory where folders with KiCad projects are located

    Returns:
        Board with new stackup read from template
    """

    stackup = KicadProject(project_path).pcb_root
    if not stackup:
        log.error(f"Stackup template PCB not found. There is no {project_path} directory.")
        sys.exit(-1)

    return stackup


def set_stackup(stackup_template: Board, target_pcb: Board, force: bool = False) -> None:
    """Set stackup from stackup_template to target_pcb. This also changes the number of layers.

    Kmake will not remove any layers by default.
    If stackup is smaller then already created project delete layers manually or ran kmake with --force flag.
    This will overwrite all existing layers. Including non-copper layers for example User.1

    Args:
        stackup_template: Board with desired stackup
        target_pcb: Board to which stackup will be imported
        force: Force layers overwrite
    """
    stackup = stackup_template.setup.stackup
    layer_map = stackup_template.layer_map

    template_copper_layers = [layer for layer in layer_map if layer.layer in LayerCopper.all]
    copper_layers = [layer for layer in target_pcb.layer_map if layer.layer in LayerCopper.all]

    if not force and len(copper_layers) > len(template_copper_layers):
        log.error("Stackup has less layers then target project. Use --force to update regardless")
        sys.exit(-1)

    # When project is empty (after kmake init-project) it don't have any layers.
    # To ensure default KiCad setup copy all layers on clean board.
    # If project is in progress, edit only copper layers
    if not target_pcb.layer_map or force:
        target_pcb.layer_map = layer_map
    else:
        for template_layer in template_copper_layers:
            copper_layer_on_board = False
            for layer in target_pcb.layer_map:
                # Compare only layers not user_names
                if layer.layer == template_layer.layer:
                    copper_layer_on_board = True
            if not copper_layer_on_board:
                target_pcb.layer_map.append(template_layer)

    target_pcb.setup.stackup = stackup
    target_pcb.to_file()
    log.info("Stackup updated successfully")


def list_stackup_templates(templates_dir: Path) -> list[str]:
    templates_dir = templates_dir / "templates" / "stackup"

    if not templates_dir.is_dir():
        log.error("Stackup template directory not found")
        sys.exit(-1)

    templates_list: list[str] = list()

    for template_path in templates_dir.iterdir():
        if not template_path.is_dir():
            continue
        templates_list.append(template_path.name)
    log.info("Detected stackup templates: ")
    for template_name in templates_list:
        log.info(f" - {template_name}")
    return templates_list


def run(pro: KicadProject, args: argparse.Namespace) -> None:
    """
    Expected template directory structure:

        templates_dir/
        └── 8L/
            ├── template.kicad_pro
            └── template.kicad_pcb
    """
    if args.list:
        list_stackup_templates(pro.kmake_config_path)
        return

    if args.stackup_template_name is None:
        log.error("The following arguments are required: stackup_template_name")
        sys.exit(-1)

    log.info("Setting new stackup")
    target_pcb = pro.pcb_root

    if not target_pcb:
        log.error("No PCB found in project")
        sys.exit(-1)

    template_path = pro.kmake_config_path / "templates" / "stackup" / args.stackup_template_name

    stackup_template = get_stackup(template_path)

    set_stackup(stackup_template, target_pcb, args.force)
