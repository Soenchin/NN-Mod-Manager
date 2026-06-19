"""Package manager — install, update, remove, rollback with backup + state tracking."""

import os
import json
import shutil
import sys
from datetime import datetime

from mcctl.scanner import scan_server, list_mods
from mcctl.modrinth import search_mod, get_latest_version, download_mod, check_updates
from mcctl.utils import parse_mod_filename


STATE_FILE = "mcctl_state.json"
BACKUP_DIR = "_backup"


# ---- State management ----

def load_state(mods_dir: str) -> dict:
    """Load mcctl_state.json from mods directory. Returns empty structure if not found."""
    path = os.path.join(mods_dir, STATE_FILE)
    if not os.path.isfile(path):
        return {"installed": {}, "regmod": {}}
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
            # Ensure both sections exist
            raw.setdefault("installed", {})
            raw.setdefault("regmod", {})
            return raw
    except (json.JSONDecodeError, OSError):
        return {"installed": {}, "regmod": {}}


def save_state(mods_dir: str, state: dict) -> None:
    """Save state to mcctl_state.json in mods directory."""
    path = os.path.join(mods_dir, STATE_FILE)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def _record_entry(state: dict, section: str, slug: str, version: str,
                  project_id: str, filename: str) -> dict:
    """Add/update an entry in state[section]. Returns updated state."""
    state[section][slug] = {
        "version": version,
        "slug": slug,
        "project_id": project_id,
        "file": filename,
        "installed_at": datetime.now().isoformat(timespec="seconds"),
    }
    return state


def _record_install(state: dict, slug: str, version: str, project_id: str,
                    filename: str) -> dict:
    """Add/update an install record in state['installed']. Returns updated state."""
    return _record_entry(state, "installed", slug, version, project_id, filename)


def _record_regmod(state: dict, slug: str, version: str, filename: str) -> dict:
    """Add/update a registered mod record in state['regmod']. Returns updated state."""
    return _record_entry(state, "regmod", slug, version, "", filename)


def _remove_record(state: dict, slug: str) -> dict:
    """Remove an entry from either 'installed' or 'regmod'. Returns updated state."""
    state["installed"].pop(slug, None)
    state["regmod"].pop(slug, None)
    return state


def _find_state_entry(state: dict, slug: str) -> dict | None:
    """Find an entry in either section. Returns entry dict or None."""
    return state["installed"].get(slug) or state.get("regmod", {}).get(slug)


def _delete_record(state: dict, slug: str):
    """Remove an entry from either state section. Modifies state in place."""
    for section in ("installed", "regmod"):
        if slug in state.get(section, {}):
            del state[section][slug]
            return


# ---- Backup helpers ----

def _backup_file(mods_dir: str, slug: str, version: str, filename: str) -> str:
    """
    Move a file to _backup/<slug>/<version>_<filename>.
    Returns backup path. Creates dirs as needed.
    """
    backup_root = os.path.join(mods_dir, BACKUP_DIR, slug)
    os.makedirs(backup_root, exist_ok=True)

    src = os.path.join(mods_dir, filename)
    if not os.path.isfile(src):
        return ""  # Nothing to back up

    backup_name = f"{version}_{filename}"
    dst = os.path.join(backup_root, backup_name)
    shutil.copy2(src, dst)
    return dst


def _find_mod_file(mods_dir: str, mod_name: str) -> str:
    """
    Fuzzy-match a mod name to a jar file in mods_dir.
    Returns the filename (not full path) of the best match, or "" if not found.
    """
    mod_name_lower = mod_name.lower()
    jars = [f for f in os.listdir(mods_dir) if f.lower().endswith(".jar")]

    # Exact parsed name match first
    for jar in jars:
        parsed = parse_mod_filename(jar)
        if parsed["name"].lower() == mod_name_lower:
            return jar

    # Substring match
    matches = [j for j in jars if mod_name_lower in j.lower()]
    if len(matches) == 1:
        return matches[0]

    # Try slug-style match (remove spaces, hyphens)
    clean_name = mod_name_lower.replace("-", "").replace("_", "").replace(" ", "")
    for jar in jars:
        parsed = parse_mod_filename(jar)
        clean_parsed = parsed["name"].lower().replace("-", "").replace("_", "").replace(" ", "")
        if clean_name == clean_parsed:
            return jar

    return ""


# ---- Register (local mod, no Modrinth lookup) ----

def register_mod(mods_dir: str, mod_name: str) -> dict:
    """
    Register an existing jar file into mcctl_state.json['regmod'].
    No Modrinth lookup. Just find the file, parse name/version, record it.
    Returns result dict.
    """
    jar = _find_mod_file(mods_dir, mod_name)
    if not jar:
        return {"error": "not_found", "message": f"No jar file found matching '{mod_name}'"}

    parsed = parse_mod_filename(jar)
    version = parsed.get("version", "unknown")
    slug = parsed["name"]

    print(f"Registering: {jar} (slug={slug}, version={version})", file=sys.stderr)

    state = load_state(mods_dir)
    _record_regmod(state, slug, version, jar)
    save_state(mods_dir, state)

    return {
        "registered": True,
        "section": "regmod",
        "slug": slug,
        "version": version,
        "file": jar,
    }


def register_all(mods_dir: str) -> list:
    """
    Scan mods_dir and register ALL jar files not yet in state.
    Returns list of registration results.
    """
    state = load_state(mods_dir)

    # Collect all known slugs (both installed and regmod)
    known = set(state.get("installed", {}).keys()) | set(state.get("regmod", {}).keys())

    results = []
    for f in sorted(os.listdir(mods_dir)):
        if not f.lower().endswith(".jar"):
            continue
        parsed = parse_mod_filename(f)
        name = parsed.get("name", "")
        slug = name.lower().replace(" ", "-")

        if slug in known:
            continue

        version = parsed.get("version", "unknown")
        print(f"Registering: {f} (slug={slug}, version={version})", file=sys.stderr)
        _record_regmod(state, slug, version, f)
        known.add(slug)

        results.append({
            "registered": True,
            "section": "regmod",
            "slug": slug,
            "version": version,
            "file": f,
        })

    save_state(mods_dir, state)
    return results


# ---- Install ----

def install_mod(mods_dir: str, mod_name: str, loader: str = "fabric",
                mc_version: str = None) -> dict:
    """
    Install a mod: search -> download -> backup old (if exists) -> write state.
    Returns result dict with install info or error.
    """
    print(f"Searching for '{mod_name}'...", file=sys.stderr)
    search_result = search_mod(mod_name, loader, mc_version)

    if "error" in search_result:
        return search_result

    project_id = search_result.get("project_id", "")
    slug = search_result.get("slug", "")
    print(f"Found: {slug} — getting latest version...", file=sys.stderr)

    ver = get_latest_version(project_id, mc_version)
    if "error" in ver:
        return ver

    download_url = ver.get("download_url", "")
    filename = ver.get("filename", "")
    if not download_url or not filename:
        return {"error": "no_download_url", "message": "No download URL or filename found"}

    # Check if a file with same name already exists
    existing = os.path.join(mods_dir, filename)
    if os.path.isfile(existing):
        # Already have this exact file
        print(f"File already exists: {filename}", file=sys.stderr)
        state = load_state(mods_dir)
        version = _extract_clean_version(ver.get("version_number", ""))
        _record_install(state, slug, version, project_id, filename)
        save_state(mods_dir, state)
        return {
            "installed": True,
            "slug": slug,
            "version": version,
            "file": filename,
            "note": "file_already_existed",
        }

    # Check if an older version of this mod exists (fuzzy match)
    old_file = _find_mod_file(mods_dir, slug)
    if old_file:
        parsed = parse_mod_filename(old_file)
        old_version = parsed.get("version", "unknown")
        print(f"Backing up old version: {old_file} ({old_version})", file=sys.stderr)
        _backup_file(mods_dir, slug, old_version, old_file)
        # Remove old file to make way for new
        os.remove(os.path.join(mods_dir, old_file))

    # Download new version
    print(f"Downloading {filename}...", file=sys.stderr)
    dl_result = download_mod(download_url, mods_dir, filename)
    if "error" in dl_result:
        return dl_result

    # Update state
    version = _extract_clean_version(ver.get("version_number", ""))
    state = load_state(mods_dir)
    _record_install(state, slug, version, project_id, filename)
    save_state(mods_dir, state)

    return {
        "installed": True,
        "slug": slug,
        "version": version,
        "file": filename,
        "size": dl_result.get("size", 0),
        "replaced": old_file or None,
    }


# ---- Remove ----

def remove_mod(mods_dir: str, mod_name: str) -> dict:
    """
    Remove a mod: find jar -> backup -> delete -> remove state.
    Returns result dict.
    """
    # Find the jar file
    jar = _find_mod_file(mods_dir, mod_name)
    if not jar:
        return {"error": "not_found", "message": f"No mod file found matching '{mod_name}'"}

    parsed = parse_mod_filename(jar)
    version = parsed.get("version", "unknown")
    slug = parsed.get("name", mod_name).lower().replace(" ", "-")

    # Backup before removing
    print(f"Backing up {jar} before removal...", file=sys.stderr)
    backup_path = _backup_file(mods_dir, slug, version, jar)

    # Delete the file
    os.remove(os.path.join(mods_dir, jar))

    # Update state — delete from whichever section it's in
    state = load_state(mods_dir)
    _delete_record(state, slug)
    save_state(mods_dir, state)

    return {
        "removed": True,
        "slug": slug,
        "version": version,
        "file": jar,
        "backup": backup_path,
    }


# ---- Update ----

def update_mod(mods_dir: str, mod_name: str, loader: str = "fabric",
               mc_version: str = None) -> dict:
    """
    Update a single mod to latest: backup old -> download new -> replace -> update state.
    """
    # Find existing file
    jar = _find_mod_file(mods_dir, mod_name)
    if not jar:
        return {"error": "not_found", "message": f"No mod file found matching '{mod_name}'"}

    parsed = parse_mod_filename(jar)
    old_version = parsed.get("version", "unknown")
    slug_guess = parsed.get("name", mod_name).lower().replace(" ", "-")

    # Search for the mod on Modrinth
    print(f"Searching for '{mod_name}'...", file=sys.stderr)
    search_result = search_mod(mod_name, loader, mc_version)
    if "error" in search_result:
        return search_result

    project_id = search_result.get("project_id", "")
    slug = search_result.get("slug", "")

    ver = get_latest_version(project_id, mc_version)
    if "error" in ver:
        return ver

    raw_version = ver.get("version_number", "")
    new_version = _extract_clean_version(raw_version)

    # Anti-fool: check if version match is suspicious
    from mcctl.modrinth import _is_version_suspicious
    if _is_version_suspicious(old_version, new_version):
        return {
            "updated": False,
            "slug": slug,
            "current": old_version,
            "latest": new_version,
            "note": "suspicious_match",
            "warning": "Latest version appears to be from a different project (major version mismatch). Not updating.",
        }

    if new_version == old_version:
        return {
            "updated": False,
            "slug": slug,
            "current": old_version,
            "latest": new_version,
            "note": "already_up_to_date",
        }

    download_url = ver.get("download_url", "")
    filename = ver.get("filename", "")
    if not download_url:
        return {"error": "no_download_url", "message": "No download URL found"}

    # Backup old version
    print(f"Backing up {jar} ({old_version})...", file=sys.stderr)
    _backup_file(mods_dir, slug, old_version, jar)

    # Remove old, download new
    os.remove(os.path.join(mods_dir, jar))
    print(f"Downloading {filename}...", file=sys.stderr)
    dl_result = download_mod(download_url, mods_dir, filename)
    if "error" in dl_result:
        return dl_result

    # Update state — remove old record, write new to installed
    state = load_state(mods_dir)
    _delete_record(state, slug)
    _record_install(state, slug, new_version, project_id, filename)
    save_state(mods_dir, state)

    return {
        "updated": True,
        "slug": slug,
        "old_version": old_version,
        "new_version": new_version,
        "old_file": jar,
        "new_file": filename,
        "size": dl_result.get("size", 0),
    }


def update_all(mods_dir: str, loader: str = "fabric", mc_version: str = None) -> list:
    """
    Check updates for all mods, then update the outdated ones.
    Skips mods registered in the 'regmod' section.
    Returns list of results.
    """
    state = load_state(mods_dir)
    regmod_slugs = set(state.get("regmod", {}).keys())

    if regmod_slugs:
        print(f"  Skipping {len(regmod_slugs)} registered mod(s) (regmod, no Modrinth lookup):", file=sys.stderr)
        for s in sorted(regmod_slugs):
            print(f"    - {s}", file=sys.stderr)

    print("Checking for updates...", file=sys.stderr)
    mods = list_mods(mods_dir)
    if not mods:
        return [{"error": "no_mods", "message": "No mods found"}]

    # Filter out regmod entries from the update list
    mods_to_check = []
    for m in mods:
        name = m.get("name", "")
        clean_name = name.lower().replace("-", "").replace("_", "").replace(" ", "")
        is_regmod = False
        for slug in regmod_slugs:
            clean_slug = slug.lower().replace("-", "").replace("_", "").replace(" ", "")
            if clean_name == clean_slug or clean_name in clean_slug or clean_slug in clean_name:
                is_regmod = True
                break
        if not is_regmod:
            mods_to_check.append(m)

    if not mods_to_check:
        print("All mods are registered (regmod) — nothing to check.", file=sys.stderr)
        return [{"updated": False, "note": "all_regmod"}]

    results = check_updates(mods_to_check, loader, mc_version)
    outdated = [m for m in results if m.get("outdated") == True]

    if not outdated:
        print("All mods are up to date.", file=sys.stderr)
        return [{"updated": False, "note": "all_up_to_date"}]

    print(f"\nUpdating {len(outdated)} outdated mods...\n", file=sys.stderr)
    update_results = []
    for mod in outdated:
        name = mod["name"]
        print(f"--- Updating {name} ---", file=sys.stderr)
        result = update_mod(mods_dir, name, loader, mc_version)
        update_results.append(result)

    return update_results


# ---- Rollback ----

def list_backups(mods_dir: str, mod_name: str = None) -> list:
    """
    List available backups. If mod_name given, filter to that mod.
    Returns list of {slug, version, file, path, size}.
    """
    backup_root = os.path.join(mods_dir, BACKUP_DIR)
    if not os.path.isdir(backup_root):
        return []

    backups = []
    for slug_dir in sorted(os.listdir(backup_root)):
        slug_path = os.path.join(backup_root, slug_dir)
        if not os.path.isdir(slug_path):
            continue

        # Filter by mod_name if given
        if mod_name:
            clean_name = mod_name.lower().replace("-", "").replace("_", "").replace(" ", "")
            clean_slug = slug_dir.lower().replace("-", "").replace("_", "").replace(" ", "")
            if clean_name not in clean_slug and clean_slug not in clean_name:
                continue

        for fname in sorted(os.listdir(slug_path)):
            if not fname.lower().endswith(".jar"):
                continue
            # Parse: <version>_<original_filename>.jar
            # Find first underscore that's followed by the original filename
            parts = fname.split("_", 1)
            if len(parts) < 2:
                version = "unknown"
                orig_file = fname
            else:
                version = parts[0]
                orig_file = parts[1]

            fpath = os.path.join(slug_path, fname)
            backups.append({
                "slug": slug_dir,
                "version": version,
                "file": orig_file,
                "backup_file": fname,
                "path": os.path.abspath(fpath),
                "size": os.path.getsize(fpath),
            })

    return backups


def rollback_mod(mods_dir: str, mod_name: str, version: str = None) -> dict:
    """
    Rollback a mod to a previous version from backup.
    If version not specified, uses the most recent backup.
    """
    backups = list_backups(mods_dir, mod_name)
    if not backups:
        return {"error": "no_backups", "message": f"No backups found for '{mod_name}'"}

    # Pick the version
    if version:
        candidates = [b for b in backups if b["version"] == version]
        if not candidates:
            available = ", ".join(sorted(set(b["version"] for b in backups)))
            return {
                "error": "version_not_found",
                "message": f"Version '{version}' not in backups. Available: {available}",
            }
        target = candidates[-1]  # Last backup of that version
    else:
        target = backups[-1]  # Most recent backup

    slug = target["slug"]
    target_version = target["version"]
    backup_path = target["path"]
    orig_filename = target["file"]

    # If a current jar exists, back it up first
    current_jar = _find_mod_file(mods_dir, mod_name)
    if current_jar:
        parsed = parse_mod_filename(current_jar)
        current_version = parsed.get("version", "unknown")
        print(f"Backing up current version: {current_jar} ({current_version})", file=sys.stderr)
        _backup_file(mods_dir, slug, current_version, current_jar)
        os.remove(os.path.join(mods_dir, current_jar))

    # Restore from backup
    dest = os.path.join(mods_dir, orig_filename)
    shutil.copy2(backup_path, dest)

    # Update state — restore to whichever section it was in
    state = load_state(mods_dir)
    old_entry = _find_state_entry(state, slug)
    section = "installed"
    if old_entry is None:
        # Check if it was in regmod before (via backup slug)
        if slug in state.get("regmod", {}):
            section = "regmod"
    elif slug in state.get("regmod", {}):
        section = "regmod"

    _delete_record(state, slug)
    if section == "regmod":
        _record_regmod(state, slug, target_version, orig_filename)
    else:
        _record_install(state, slug, target_version, "", orig_filename)
    save_state(mods_dir, state)

    return {
        "rolled_back": True,
        "slug": slug,
        "version": target_version,
        "file": orig_filename,
        "restored_from": backup_path,
    }


# ---- Utilities ----

def _extract_clean_version(raw: str) -> str:
    """Extract clean version from Modrinth version_number string."""
    from mcctl.modrinth import _extract_version
    return _extract_version(raw)
