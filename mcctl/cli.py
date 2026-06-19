#!/usr/bin/env python3
"""mcctl — AI-friendly Minecraft Server Management CLI."""

import argparse
import json
import sys
import os

from mcctl.scanner import scan_server, list_mods
from mcctl.modrinth import search_mod, check_updates, download_mod
from mcctl.crash import list_crash_reports, analyze_crash, analyze_latest
from mcctl.packman import (
    install_mod, update_mod, update_all, remove_mod, rollback_mod, list_backups,
    register_mod, register_all
)


def cmd_scan(args):
    result = scan_server(args.server_dir)
    print(json.dumps(result, indent=2, ensure_ascii=False))


def cmd_mod(args):
    if args.action == "list":
        mods = list_mods(args.server_dir)
        print(json.dumps(mods, indent=2, ensure_ascii=False))

    elif args.action == "check-update":
        mods = list_mods(args.server_dir)
        if not mods or (len(mods) == 1 and "error" in mods[0]):
            print(json.dumps(mods, indent=2, ensure_ascii=False))
            return

        # Infer loader and version from scan
        scan = scan_server(args.server_dir)
        loader = scan.get("loader", "fabric")
        mc_version = args.mc_version or scan.get("mc_version", "")

        results = check_updates(mods, loader, mc_version)
        print(json.dumps(results, indent=2, ensure_ascii=False))

    elif args.action == "report":
        mods = list_mods(args.server_dir)
        if not mods or (len(mods) == 1 and "error" in mods[0]):
            print(json.dumps(mods, indent=2, ensure_ascii=False))
            return

        scan = scan_server(args.server_dir)
        loader = scan.get("loader", "fabric")
        mc_version = args.mc_version or scan.get("mc_version", "")
        mods_dir = scan.get("mods_dir", args.server_dir)

        results = check_updates(mods, loader, mc_version)
        outdated = [m for m in results if m.get("outdated") == True]
        uptodate = [m for m in results if m.get("outdated") == False]
        suspicious = [m for m in results if m.get("outdated") is None
                      and "suspicious" in str(m.get("source", ""))]
        unknown = [m for m in results if m.get("outdated") is None
                   and "suspicious" not in str(m.get("source", ""))]

        md = []
        md.append("# Mod Update Report")
        md.append("")
        md.append(f"**Server:** {os.path.abspath(mods_dir)}  ")
        md.append(f"**Loader:** {loader} | **MC:** {mc_version}  ")
        md.append(f"**Total:** {len(results)} mods | Outdated: {len(outdated)} | OK: {len(uptodate)} | Suspicious: {len(suspicious)} | Unknown: {len(unknown)}")
        md.append("")

        if outdated:
            md.append("## Outdated")
            md.append("")
            md.append("| Mod | Current | Latest | Source |")
            md.append("|---|---|---|---|")
            for m in outdated:
                md.append(f"| {m['name']} | {m['version']} | {m.get('latest','?')} | {m.get('source','?')} |")
            md.append("")

        if suspicious:
            md.append("## Suspicious (likely cross-project match)")
            md.append("")
            md.append("| Mod | Current | Online | Source |")
            md.append("|---|---|---|---|")
            for m in suspicious:
                src = m.get('source','?').replace('?suspicious','')
                md.append(f"| {m['name']} | {m['version']} | {m.get('latest','?')} | {src} |")
            md.append("")

        if unknown:
            md.append("## Unknown (not found on Modrinth)")
            md.append("")
            for m in unknown:
                md.append(f"- **{m['name']}** ({m['version']}) — {m.get('source','?')}")
            md.append("")

        if uptodate:
            md.append("## Up-to-date")
            md.append("")
            for m in uptodate[:20]:
                md.append(f"- {m['name']} ({m['version']})")
            if len(uptodate) > 20:
                md.append(f"- ... and {len(uptodate)-20} more")
            md.append("")

        report = "\n".join(md)
        report_path = os.path.join(os.path.dirname(mods_dir) or mods_dir, "mcctl_report.md")
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report)

        print(report)
        print(f"\nReport saved to: {os.path.abspath(report_path)}", file=sys.stderr)

    elif args.action == "register":
        scan = scan_server(args.server_dir)
        mods_dir = scan.get("mods_dir", args.server_dir)

        if args.mod_name:
            # Register a single mod
            result = register_mod(mods_dir, args.mod_name)
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            # Register all unregistered mods
            results = register_all(mods_dir)
            print(json.dumps(results, indent=2, ensure_ascii=False))

    elif args.action == "install":
        if not args.mod_name:
            print(json.dumps({"error": "mod_name is required for install"}, ensure_ascii=False))
            return

        scan = scan_server(args.server_dir)
        loader = args.loader or scan.get("loader", "fabric")
        mc_version = args.mc_version or scan.get("mc_version", "")
        mods_dir = scan.get("mods_dir", args.server_dir)

        result = install_mod(mods_dir, args.mod_name, loader, mc_version)
        print(json.dumps(result, indent=2, ensure_ascii=False))

    elif args.action == "update":
        scan = scan_server(args.server_dir)
        loader = args.loader or scan.get("loader", "fabric")
        mc_version = args.mc_version or scan.get("mc_version", "")
        mods_dir = scan.get("mods_dir", args.server_dir)

        if args.mod_name:
            result = update_mod(mods_dir, args.mod_name, loader, mc_version)
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            results = update_all(mods_dir, loader, mc_version)
            print(json.dumps(results, indent=2, ensure_ascii=False))

    elif args.action == "remove":
        if not args.mod_name:
            print(json.dumps({"error": "mod_name is required for remove"}, ensure_ascii=False))
            return

        scan = scan_server(args.server_dir)
        mods_dir = scan.get("mods_dir", args.server_dir)

        result = remove_mod(mods_dir, args.mod_name)
        print(json.dumps(result, indent=2, ensure_ascii=False))

    elif args.action == "rollback":
        if not args.mod_name:
            print(json.dumps({"error": "mod_name is required for rollback"}, ensure_ascii=False))
            return

        scan = scan_server(args.server_dir)
        mods_dir = scan.get("mods_dir", args.server_dir)
        version = args.version if hasattr(args, "version") and args.version else None

        result = rollback_mod(mods_dir, args.mod_name, version)
        print(json.dumps(result, indent=2, ensure_ascii=False))

    elif args.action == "backups":
        scan = scan_server(args.server_dir)
        mods_dir = scan.get("mods_dir", args.server_dir)

        result = list_backups(mods_dir, args.mod_name)
        print(json.dumps(result, indent=2, ensure_ascii=False))

    else:
        print(json.dumps({"error": f"Unknown action: {args.action}"}, ensure_ascii=False))


def cmd_crash(args):
    if args.action == "list":
        reports = list_crash_reports(args.server_dir)
        print(json.dumps(reports, indent=2, ensure_ascii=False))

    elif args.action == "analyze":
        if args.report_id:
            filepath = os.path.join(args.server_dir, "crash-reports", args.report_id)
            result = analyze_crash(filepath)
        else:
            result = analyze_latest(args.server_dir)
        print(json.dumps(result, indent=2, ensure_ascii=False))

    else:
        print(json.dumps({"error": f"Unknown crash action: {args.action}"}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(
        prog="mcctl",
        description="AI-friendly Minecraft Server Management CLI",
    )
    sub = parser.add_subparsers(dest="command")

    # ---- scan ----
    p_scan = sub.add_parser("scan", help="Scan a Minecraft server directory")
    p_scan.add_argument("server_dir", help="Path to server directory")
    p_scan.set_defaults(func=cmd_scan)

    # ---- mod ----
    p_mod = sub.add_parser("mod", help="Manage mods")
    p_mod.add_argument("action", choices=["list", "check-update", "register", "install", "update", "remove", "rollback", "backups", "report"],
                       help="Action to perform")
    p_mod.add_argument("server_dir", help="Path to server directory (or mods directory)")
    p_mod.add_argument("mod_name", nargs="?", default=None, help="Mod name")
    p_mod.add_argument("--loader", default=None, help="Mod loader (fabric/forge/neoforge)")
    p_mod.add_argument("--mc-version", default=None, help="Minecraft version")
    p_mod.set_defaults(func=cmd_mod)

    # ---- crash ----
    p_crash = sub.add_parser("crash", help="Analyze crash reports")
    p_crash.add_argument("action", choices=["list", "analyze"],
                         help="Action: list crash reports or analyze one")
    p_crash.add_argument("server_dir", help="Path to server directory")
    p_crash.add_argument("report_id", nargs="?", default=None,
                         help="Crash report filename (optional, defaults to latest)")
    p_crash.set_defaults(func=cmd_crash)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    args.func(args)


if __name__ == "__main__":
    main()
