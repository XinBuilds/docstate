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

    doctor_parser = subparsers.add_parser("doctor", help="show what each configured check covers")
    doctor_parser.add_argument("--config", default="docstate.toml", help="path to docstate.toml")
    doctor_parser.add_argument("--json", action="store_true", help="print the report as JSON")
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
        if args.command == "doctor":
            result = check_project(config)
            def empty(detail: dict) -> bool:
                if detail["rule"] == "references":
                    return detail.get("pointers", 0) == 0
                if detail["rule"] == "catalog":
                    return detail.get("rows", 0) == 0 or detail.get("dirs", 0) == 0
                return detail.get("files", 0) == 0

            zero = [detail for detail in result.details if empty(detail)]
            errors = sum(1 for finding in result.findings if finding.severity == "error")
            warnings = sum(1 for finding in result.findings if finding.severity == "warning")
            if args.json:
                print(
                    json.dumps(
                        {
                            "config": str(config.path),
                            "dialect": config.dialect,
                            "files": result.files,
                            "coverage": result.coverage,
                            "checks": result.details,
                            "counts": {"error": errors, "warning": warnings},
                            "zero_coverage": zero,
                        },
                        ensure_ascii=False,
                    )
                )
                return 0
            print(f"config: {config.path} · dialect {config.dialect}")
            for key, value in result.coverage.items():
                print(f"  {key:<18} {value}")
            print(f"  files              {result.files} distinct")
            print(f"  findings           {len(result.findings)} (error {errors} / warning {warnings})")
            for detail in zero:
                label = detail.get("key") or detail.get("registry") or detail.get("index") or detail["rule"]
                print(f"warning: {detail['rule']} ({label}) matched 0 files")
            return 0
        if args.command == "render":
            changed, blocks = render_project(config)
            print(f"render: {len(changed)} files changed, {blocks} blocks")
            return 0

        result = check_project(config)
        if args.json:
            payload = {
                "files": result.files,
                "blocks": result.blocks,
                "coverage": result.coverage,
                "counts": {
                    "error": sum(1 for finding in result.findings if finding.severity == "error"),
                    "warning": sum(1 for finding in result.findings if finding.severity == "warning"),
                },
                "findings": [finding.as_dict() for finding in result.findings],
            }
            print(json.dumps(payload, ensure_ascii=False))
            if args.strict and payload["counts"]["error"]:
                return 1
            return 0
        for finding in result.findings:
            print(finding.format())
        print(f"check: {result.files} files, {result.blocks} blocks; {len(result.findings)} findings")
        if args.strict and any(finding.severity == "error" for finding in result.findings):
            return 1
        return 0
    except DocstateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
