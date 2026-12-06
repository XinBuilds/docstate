from __future__ import annotations

import argparse
import json
import sys
from importlib import metadata

from .check import check_project
from .config import load_config
from .errors import DocstateError
from .render import render_project


def _version() -> str:
    try:
        return metadata.version("docstate")
    except metadata.PackageNotFoundError:
        from . import __version__

        return __version__


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="docstate")
    parser.add_argument("--version", action="store_true", help="print the package version")
    subparsers = parser.add_subparsers(dest="command")

    render_parser = subparsers.add_parser("render", help="rewrite generated blocks")
    render_parser.add_argument("--config", default="docstate.toml", help="path to docstate.toml")

    check_parser = subparsers.add_parser("check", help="check blocks and relative links")
    check_parser.add_argument("--config", default="docstate.toml", help="path to docstate.toml")
    check_parser.add_argument("--strict", action="store_true", help="exit 1 when findings exist")
    check_parser.add_argument("--json", action="store_true", help="print findings as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.version:
        print(_version())
        return 0
    if not args.command:
        parser.print_help()
        return 2

    try:
        config = load_config(args.config)
        if args.command == "render":
            changed, blocks = render_project(config)
            print(f"render: {len(changed)} files changed, {blocks} blocks")
            return 0

        findings, files_count, blocks = check_project(config)
        if args.json:
            payload = {
                "files": files_count,
                "blocks": blocks,
                "counts": {
                    "error": sum(1 for finding in findings if finding.severity == "error"),
                    "warning": sum(1 for finding in findings if finding.severity == "warning"),
                },
                "findings": [finding.as_dict() for finding in findings],
            }
            print(json.dumps(payload, ensure_ascii=False))
            if args.strict and payload["counts"]["error"]:
                return 1
            return 0
        for finding in findings:
            print(finding.format())
        print(f"check: {files_count} files, {blocks} blocks; {len(findings)} findings")
        if args.strict and any(finding.severity == "error" for finding in findings):
            return 1
        return 0
    except DocstateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
