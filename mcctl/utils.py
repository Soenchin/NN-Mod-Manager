"""Mod filename parser — the hardest part of this whole tool."""

import re
import os

# Tokens that indicate loader/mc-version, not mod name
_FILLER_TOKENS = {
    "fabric", "forge", "neoforge", "quilt", "refabricated", "soenchin",
}

# Patterns that look like mc version tokens
_MC_VERSION_RE = re.compile(r"^mc[\d.]+$", re.IGNORECASE)
# Patterns that look like semver: X.Y.Z or vX.Y.Z
_SEMVER_RE = re.compile(r"^v?\d+\.\d+(?:\.\d+)?([\-+.].+)?$")
# Looks like an MC version (1.7 through 1.25+)
_MC_VERSION_LIKE = re.compile(r"^1\.(1[4-9]|2\d)(?:\.\d+)?$")
# Chinese bracket prefix: [xxx]
_CHINESE_PREFIX_RE = re.compile(r"^\[[^\]]*\]\s*")


def parse_mod_filename(filename: str) -> dict:
    """
    Parse a Minecraft mod filename into {name, version, file}.
    
    Handles the chaos of real-world mod naming:
      - Chinese prefixes like [动态环境]
      - Double .jar extensions
      - Semver with +build metadata
      - v-prefixed versions
      - Loader keywords embedded in names
    """
    result = {"name": "", "version": "unknown", "file": filename}
    raw = filename

    # Strip .jar (and double .jar.jar)
    while raw.lower().endswith(".jar"):
        raw = raw[:-4]

    # Strip Chinese prefix
    raw = _CHINESE_PREFIX_RE.sub("", raw).strip()

    if not raw:
        result["name"] = filename
        return result

    # Split into tokens (keep original to detect case)
    tokens = []
    # First split by ' ' then each part by common separators
    parts = raw.split(" ")
    for part in parts:
        sub_tokens = re.split(r"[-_+]", part)
        tokens.extend(t for t in sub_tokens if t)

    if not tokens:
        result["name"] = raw
        return result

    # Find version token — collect ALL semver matches, prefer non-MC-looking
    version_candidates = []
    for i, token in enumerate(tokens):
        if _SEMVER_RE.match(token):
            version_candidates.append((i, token))

    if not version_candidates:
        # No version found — whole thing is the name
        result["name"] = raw
        return result

    # Prefer non-MC-looking versions (skip 1.14+ tokens)
    non_mc = [(i, t) for i, t in version_candidates if not _MC_VERSION_LIKE.match(t.lstrip("v"))]
    if non_mc:
        # Use the last non-MC version
        version_idx, version_token = non_mc[-1]
    else:
        # All look like MC versions, use the last one
        version_idx, version_token = version_candidates[-1]

    # Strip leading 'v' from version
    if version_token.lower().startswith("v"):
        version_token = version_token[1:]
    result["version"] = version_token

    # Build name from tokens before version, filtering fillers
    name_parts = []
    for i in range(version_idx):
        token = tokens[i]
        # Skip filler tokens like 'fabric'/'forge', but only if not the first token
        if i > 0 and token.lower() in _FILLER_TOKENS:
            continue
        if _MC_VERSION_RE.match(token):
            continue
        if _SEMVER_RE.match(token):
            continue
        name_parts.append(token)

    if name_parts:
        result["name"] = "-".join(name_parts)
    else:
        result["name"] = raw

    return result


def infer_loader(mods_dir: str) -> str:
    """Detect mod loader by scanning jar filenames."""
    loaders = {"fabric": 0, "forge": 0, "neoforge": 0, "quilt": 0}
    try:
        for f in os.listdir(mods_dir):
            low = f.lower()
            if not low.endswith(".jar"):
                continue
            for loader in loaders:
                if loader in low:
                    loaders[loader] += 1
    except FileNotFoundError:
        return "unknown"

    best = max(loaders, key=loaders.get)
    if loaders[best] == 0:
        return "unknown"
    return best


def infer_mc_version(mods_dir: str) -> str:
    """Try to detect MC version from filenames."""
    # Common patterns: 1.20.1, 1.21.4, mc1.20.1
    version_counts = {}
    ver_re = re.compile(r"(\d+\.\d+(?:\.\d+)?)")
    mc_ver_re = re.compile(r"mc(\d+\.\d+(?:\.\d+)?)", re.IGNORECASE)

    try:
        for f in os.listdir(mods_dir):
            if not f.lower().endswith(".jar"):
                continue
            # Prefer explicit mc-prefixed versions
            m = mc_ver_re.search(f)
            if m:
                v = m.group(1)
                version_counts[v] = version_counts.get(v, 0) + 3  # weight higher
                continue
            # Fall back to any version pattern
            matches = ver_re.findall(f)
            for v in matches:
                # Filter obviously-not-MC versions (too small like 0.3 or too specific)
                parts = v.split(".")
                if len(parts) >= 2 and parts[0] == "1":
                    version_counts[v] = version_counts.get(v, 0) + 1
    except FileNotFoundError:
        return "unknown"

    if not version_counts:
        return "unknown"
    return max(version_counts, key=version_counts.get)


def is_jar_file(filename: str) -> bool:
    """Check if a file is a valid mod jar."""
    return filename.lower().endswith(".jar") and os.path.isfile(filename) if isinstance(filename, str) else filename.lower().endswith(".jar")
