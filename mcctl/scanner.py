"""Server scanner — scan and mod list."""

import os
import json
from .utils import parse_mod_filename, infer_loader, infer_mc_version, is_jar_file


def scan_server(server_dir: str) -> dict:
    """Scan a Minecraft server directory and return structured info."""
    result = {
        "server_dir": os.path.abspath(server_dir),
        "loader": "unknown",
        "mc_version": "unknown",
        "mod_count": 0,
        "mods_dir": "",
    }

    # Find mods directory
    mods_dir = os.path.join(server_dir, "mods")
    if not os.path.isdir(mods_dir):
        # Try without subdirectory — maybe the user pointed directly at mods
        if os.path.isdir(server_dir) and any(
            f.lower().endswith(".jar") for f in os.listdir(server_dir)
        ):
            mods_dir = server_dir
        else:
            result["error"] = f"No mods directory found in {server_dir}"
            return result

    result["mods_dir"] = os.path.abspath(mods_dir)

    # Count jars
    jar_count = 0
    for f in os.listdir(mods_dir):
        full = os.path.join(mods_dir, f)
        if os.path.isfile(full) and f.lower().endswith(".jar"):
            jar_count += 1
    result["mod_count"] = jar_count

    result["loader"] = infer_loader(mods_dir)
    result["mc_version"] = infer_mc_version(mods_dir)

    return result


def list_mods(server_dir: str, mods_dir: str = None) -> list:
    """List all mods in the server's mods directory with parsed metadata."""
    if mods_dir is None:
        mods_dir = os.path.join(server_dir, "mods")
        if not os.path.isdir(mods_dir):
            # Maybe user pointed directly at mods
            mods_dir = server_dir

    if not os.path.isdir(mods_dir):
        return [{"error": f"Directory not found: {mods_dir}"}]

    mods = []
    for f in sorted(os.listdir(mods_dir)):
        full = os.path.join(mods_dir, f)
        if not os.path.isfile(full):
            continue
        if not f.lower().endswith(".jar"):
            continue

        info = parse_mod_filename(f)
        mods.append(info)

    return mods
