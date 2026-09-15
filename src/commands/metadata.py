import argparse
import datetime
import logging
from datetime import date

from askiff import Project
from askiff.board import Board
from askiff.common import TitleBlock, TitleBlockComment
from askiff.gritems import GrTextPCB
from git import Repo

log = logging.getLogger(__name__)


def add_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "metadata",
        help="""
        Sets current date in KiCad files title block.
        Stamps KiCad files title block & pcb with SHA.
        """,
    )
    parser.set_defaults(func=run)
    parser.add_argument(
        "--stamp-sha-pcb",
        dest="stamp_sha_pcb",
        action="store_true",
        help="Update PCB silkscreen with SHA.",
    )
    parser.add_argument(
        "--stamp-sha-title-block",
        dest="stamp_sha_blocks",
        action="store_true",
        help="Update schematic & PCB title blocks with latest git SHA.",
    )
    parser.add_argument(
        "--stamp-date",
        dest="stamp_date",
        action="store_true",
        help="Update schematic & PCB title blocks with date of last Project file modification.",
    )
    parser.add_argument(
        "-s",
        "--sha",
        dest="sha",
        action="store_true",
        help="Print SHA of the last commit.",
    )
    parser.add_argument(
        "-d",
        "--date",
        dest="date",
        action="store_true",
        help="Print KiCad files date.",
    )
    parser.add_argument(
        "-c",
        "--check-date",
        dest="check_date",
        action="store_true",
        help="Check if date inside KiCad title blocks matches last modification date.",
    )


def run(pro: Project, args: argparse.Namespace) -> None:
    sha = get_sha(pro)
    if args.sha:
        print(sha)
        exit(0)
    if args.date:
        print(get_titleblock_date(pro).isoformat())
        exit(0)
    if args.check_date:
        check_date(pro)
        exit(0)
    if args.stamp_date:
        for file in pro.sch + pro.pcb:
            file.title_block.date = datetime.datetime.now().date().isoformat()
            log.info(f"Set title block date in {file.fs_path}")
    if args.stamp_sha_blocks:
        for file in pro.sch + pro.pcb:
            stamp_title_block_with_sha(file.title_block, sha)
            log.info(f"Set title block SHA in {file.fs_path}")
    if args.stamp_sha_pcb:
        if pro.pcb_root:
            stamp_pcb_silkscreen_with_sha(pro.pcb_root, sha)
            log.info(f"Set PCB silkscreen SHA in {pro.pcb_root.fs_path}")
    pro.save()


def stamp_title_block_with_sha(title_block: TitleBlock, sha: str) -> None:
    found: bool = False
    for comment in title_block.comment:
        if comment.content.startswith("Commit: "):
            comment.content = f"Commit: {sha}"
            found = True
            break
    if not found:
        sha_comment = TitleBlockComment(number=len(title_block.comment) + 1, content=f"Commit: {sha}")
        title_block.comment.append(sha_comment)


def stamp_pcb_silkscreen_with_sha(pcb: Board, sha: str) -> None:
    for item in pcb.graphic_items:
        if not isinstance(item, GrTextPCB):
            continue
        if "########" in item.text:
            item.text = item.text.replace("########", sha)


def get_titleblock_date(pro: Project) -> date:
    raw_dates = [f.title_block.date for f in (pro.pcb + pro.sch) if f.title_block and f.title_block.date]
    if len(raw_dates) != len(pro.pcb + pro.sch):
        log.error("Date not set in all KiCad files.")
        exit(1)
    unique_dates = set(raw_dates)
    if not raw_dates:
        log.error("Date not set in any KiCad files.")
        exit(1)
    if len(unique_dates) > 1:
        log.error(f"Different dates across KiCad files: {unique_dates}")
        exit(1)
    return date.fromisoformat(raw_dates[0])


def check_date(pro: Project) -> None:
    repo = Repo(pro.fs_path)
    design_files = [f.fs_path.relative_to(pro.fs_path) for f in (*pro.sch, *pro.pcb) if f.fs_path is not None]
    staged_files = [item.a_path for item in repo.index.diff("HEAD")]
    unstaged_files = [item.a_path for item in repo.index.diff(None)]
    if any(
        str(file).endswith(".kicad_pcb") or str(file).endswith(".kicad_sch")
        for file in staged_files + unstaged_files + repo.untracked_files
    ):
        expected_date = datetime.datetime.now().date()
    else:
        latest_commit = next(repo.iter_commits(paths=design_files, max_count=1))
        expected_date = latest_commit.committed_datetime.date()
    detected_date = get_titleblock_date(pro)
    if expected_date != detected_date:
        log.error(
            (
                f"Title block date is incorrect.\n"
                f"Expected: {expected_date.isoformat()}\n"
                f"Detected: {detected_date.isoformat()}"
            )
        )
        exit(1)
    log.info(f"Title block date is correct.\nDetected date: {detected_date.isoformat()}")


def get_sha(pro: Project) -> str:
    repo = Repo(pro.fs_path)
    commit = next(repo.iter_commits())
    return commit.hexsha[0:8]
