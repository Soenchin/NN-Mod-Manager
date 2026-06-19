"""Modrinth API v2 client — search, versions, download."""

import urllib.request
import urllib.parse
import json
import os
import re
import sys
import time


MODRINTH_API = "https://api.modrinth.com/v2"
HEADERS = {
    "User-Agent": "mcctl/0.1.0 (AI-friendly Minecraft CLI; github.com/Soenchin/mcctl)",
    "Accept": "application/json",
}

_SEMVER_CLEAN = re.compile(r"(\d+\.\d+(?:\.\d+)*)")


def _parse_semver(version: str) -> tuple:
    """Parse a version string into a comparable tuple of ints. Returns (0,) on failure."""
    m = _SEMVER_CLEAN.search(version)
    if not m:
        return (0,)
    parts = m.group(1).split(".")
    try:
        return tuple(int(p) for p in parts)
    except ValueError:
        return (0,)


def _is_version_suspicious(current: str, latest: str) -> bool:
    """
    Detect suspicious version matches where the 'latest' version is clearly from
    a different project. Heuristics:
    - latest major version is significantly LOWER than current → wrong project match
    - latest version is >= 2x larger than current → could be wrong project
    """
    cur = _parse_semver(current)
    lat = _parse_semver(latest)

    if cur == (0,) or lat == (0,):
        return False  # Can't compare, trust it

    # If latest major is lower than current major, suspicious
    if lat[0] < cur[0]:
        return True

    # If latest is more than 3x larger AND actually different, suspicious
    if len(cur) >= 2 and len(lat) >= 2 and lat[0] > cur[0] and lat[0] >= cur[0] * 3:
        return True

    return False


def _extract_version(raw: str) -> str:
    """Extract a clean semver from a messy version string like 'mc1.20.1-0.11.4-fabric'."""
    matches = _SEMVER_CLEAN.findall(raw)
    if not matches:
        return raw
    # Skip MC-looking versions (1.14+), prefer the actual mod version
    mc_like = re.compile(r"^1\.(1[4-9]|2\d)")
    for v in matches:
        if not mc_like.match(v):
            return v
    return matches[-1] if matches else raw


def _api_get(path: str, params: dict = None, timeout: int = 30) -> dict | list:
    """Make a GET request to Modrinth API. Returns dict with 'error' key on failure."""
    url = f"{MODRINTH_API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read().decode("utf-8")
            return json.loads(data)
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}", "message": str(e)}
    except urllib.error.URLError as e:
        return {"error": "Network error", "message": str(e.reason)}
    except OSError as e:
        return {"error": "Connection error", "message": str(e)}


def search_mod(mod_name: str, loader: str = "fabric", mc_version: str = None) -> dict:
    """
    Search for a mod on Modrinth.
    Returns the best match or error dict.
    """
    facets = [[f"categories:{loader}"]]
    if mc_version:
        facets.append([f"versions:{mc_version}"])

    params = {
        "query": mod_name,
        "limit": 1,
        "facets": json.dumps(facets),
    }

    result = _api_get("/search", params)
    if isinstance(result, dict) and "error" in result:
        return result

    hits = result.get("hits", []) if isinstance(result, dict) else result
    if not hits or len(hits) == 0:
        return {"error": "not_found", "message": f"No mod found for '{mod_name}'"}

    hit = hits[0]
    return {
        "slug": hit.get("slug", ""),
        "title": hit.get("title", ""),
        "description": hit.get("description", ""),
        "project_id": hit.get("project_id", ""),
        "version_id": hit.get("latest_version", ""),
    }


def get_latest_version(project_id: str, mc_version: str = None) -> dict:
    """
    Get latest version info for a project.
    """
    params = {}
    if mc_version:
        params["game_versions"] = json.dumps([mc_version])

    result = _api_get(f"/project/{project_id}/version", params)
    
    if isinstance(result, dict) and "error" in result:
        return result

    if not result or len(result) == 0:
        return {"error": "no_versions", "message": "No versions found"}

    # First result is latest for the given filters
    ver = result[0]
    files = ver.get("files", [])
    primary = files[0] if files else {}

    return {
        "version_number": ver.get("version_number", "unknown"),
        "name": ver.get("name", ""),
        "game_versions": ver.get("game_versions", []),
        "loaders": ver.get("loaders", []),
        "download_url": primary.get("url", ""),
        "filename": primary.get("filename", ""),
        "size": primary.get("size", 0),
    }


def download_mod(download_url: str, dest_dir: str, filename: str = None) -> dict:
    """
    Download a mod from URL to destination directory.
    Shows progress in the console.
    """
    os.makedirs(dest_dir, exist_ok=True)

    if not filename:
        # Extract filename from URL or Content-Disposition
        filename = download_url.split("/")[-1]

    dest_path = os.path.join(dest_dir, filename)

    req = urllib.request.Request(download_url, headers=HEADERS)
    
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            downloaded = 0
            chunk_size = 8192
            
            with open(dest_path, "wb") as f:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = int(downloaded / total * 100)
                        bar = "#" * (pct // 5) + "-" * (20 - pct // 5)
                        print(f"\r  [{bar}] {pct}% ({downloaded}/{total})", end="", flush=True)
            
            if total > 0:
                print()  # newline after progress bar

    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}", "message": str(e)}
    except urllib.error.URLError as e:
        return {"error": "Network error", "message": str(e.reason)}

    file_size = os.path.getsize(dest_path)
    return {
        "downloaded": True,
        "path": os.path.abspath(dest_path),
        "filename": filename,
        "size": file_size,
    }


def check_updates(mods: list, loader: str = "fabric", mc_version: str = None) -> list:
    """
    Check a list of mods for updates.
    Each mod should have at least 'name' and 'version' fields.
    Returns the mod list augmented with 'latest', 'outdated', 'source' fields.
    """
    total = len(mods)
    results = []
    for idx, mod in enumerate(mods):
        entry = dict(mod)
        name = mod.get("name", "")
        current_version = mod.get("version", "unknown")

        # Progress indicator (on stderr so JSON output stays clean)
        pct = (idx + 1) * 100 // total
        bar = "#" * (pct // 5) + "-" * (20 - pct // 5)
        print(f"\r  [{bar}] {idx+1}/{total} ({pct}%)  {name}", end="", flush=True, file=sys.stderr)

        if current_version == "unknown":
            entry["outdated"] = False
            entry["source"] = "unknown_version"
            results.append(entry)
            continue

        # Search Modrinth for the mod
        search_result = search_mod(name, loader, mc_version)
        
        if "error" in search_result:
            entry["outdated"] = None  # unknown — couldn't check
            entry["source"] = search_result.get("error", "unknown")
            results.append(entry)
            continue

        # Get the actual latest version number from the versions API
        project_id = search_result.get("project_id", "")
        slug = search_result.get("slug", "")
        entry["source"] = slug

        ver_result = get_latest_version(project_id, mc_version)
        if "error" in ver_result:
            entry["outdated"] = None
            entry["latest"] = ver_result.get("error", "unknown")
            results.append(entry)
            continue

        raw_version = ver_result.get("version_number", "")
        latest_version = _extract_version(raw_version)
        entry["latest"] = latest_version

        if _is_version_suspicious(current_version, latest_version):
            entry["outdated"] = None  # Mark as unverifiable
            entry["source"] = entry.get("source", "") + "?suspicious"
        else:
            entry["outdated"] = (current_version != latest_version)

        # Small delay to be nice to the API
        time.sleep(0.1)
        results.append(entry)

    print(file=sys.stderr)  # newline after progress bar
    return results
