"""Crash report parser — reads Minecraft crash reports and extracts structured info."""

import os
import re
import glob


def list_crash_reports(server_dir: str) -> list:
    """
    List all crash reports in the server's crash-reports directory.
    Returns list of dicts with {id, file, time, description}.
    """
    crash_dir = os.path.join(server_dir, "crash-reports")
    if not os.path.isdir(crash_dir):
        return []

    reports = []
    pattern = os.path.join(crash_dir, "crash-*.txt")
    for f in sorted(glob.glob(pattern), reverse=True):
        info = parse_crash_header(f)
        if info:
            reports.append({
                "id": os.path.basename(f),
                "file": f,
                "time": info.get("time", "unknown"),
                "description": info.get("description", "unknown"),
            })

    return reports


def analyze_crash(filepath: str) -> dict:
    """
    Fully analyze a crash report file.
    Returns structured JSON with error info, stack trace, and suspected mods.
    """
    if not os.path.isfile(filepath):
        return {"error": "file_not_found", "message": f"File not found: {filepath}"}

    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except Exception as e:
        return {"error": "read_error", "message": str(e)}

    result = {
        "file": os.path.abspath(filepath),
        "time": "",
        "description": "",
        "error_type": "",
        "error_message": "",
        "suspected_mods": [],
        "stack_trace": [],
    }

    lines = content.split("\n")

    # Extract time
    for line in lines:
        if line.startswith("Time:"):
            result["time"] = line.replace("Time:", "").strip()
            break

    # Extract description
    for line in lines:
        if line.startswith("Description:"):
            result["description"] = line.replace("Description:", "").strip()
            break

    # Find the error/exception line
    error_re = re.compile(r"^([\w.]+(?:Exception|Error|Error$))(?::\s*(.*))?")
    stack_start = -1
    for i, line in enumerate(lines):
        m = error_re.match(line.strip())
        if m:
            if stack_start == -1:  # First error is the root cause
                result["error_type"] = m.group(1)
                result["error_message"] = m.group(2) or ""
                stack_start = i
            break

    # Collect stack trace
    if stack_start >= 0:
        for i in range(stack_start, len(lines)):
            line = lines[i].strip()
            if not line:
                continue
            # Stack frame lines start with "at "
            if line.startswith("at "):
                result["stack_trace"].append(line[3:].strip())
                continue
            # Stop at "A detailed walkthrough" or blank line after we've collected frames
            if result["stack_trace"] and (
                line.startswith("--") or
                line.startswith("A detailed walkthrough") or
                line.startswith("Stacktrace:") or
                "at " not in line
            ):
                # Only break if the non-stack section has started
                if line.startswith("--") or line.startswith("A detailed"):
                    break

    # Detect suspected mods from stack trace
    result["suspected_mods"] = _extract_suspected_mods(result["stack_trace"])

    # If no stack trace found, try alternative format (logs/latest.log style)
    if not result["error_type"] and not result["stack_trace"]:
        result["raw"] = content[:2000]  # Include first 2000 chars for manual review
        result["error"] = "unrecognized_format"
        result["message"] = "Could not parse crash format. See 'raw' field."

    return result


def analyze_latest(server_dir: str) -> dict:
    """Analyze the most recent crash report in crash-reports/."""
    crash_dir = os.path.join(server_dir, "crash-reports")
    if not os.path.isdir(crash_dir):
        return {"error": "no_crash_reports", "message": f"No crash-reports directory found at {crash_dir}"}

    pattern = os.path.join(crash_dir, "crash-*.txt")
    files = sorted(glob.glob(pattern))
    if not files:
        return {"error": "no_crash_files", "message": "No crash report files found"}

    return analyze_crash(files[-1])


def _extract_suspected_mods(stack_trace: list) -> list:
    """
    Extract likely mod names from stack trace class paths.
    Uses common mod package naming patterns.
    """
    suspect_re = re.compile(
        r"^(?:net|com|org|io|me|dev|ru|cn|top|xyz|club|moe|fun|land|team|space|site|wiki|one)"
        r"\.([\w]+(?:[./][\w]+)*)"
    )

    mod_names = {}
    # Known non-mod prefixes (Mojang, Java standard libs, Minecraft itself)
    skip_prefixes = {
        "net.minecraft", "com.mojang", "java.", "javax.", "jdk.",
        "sun.", "it.unimi", "com.google", "org.apache",
        "org.lwjgl", "org.joml", "com.mojang.blaze3d",
        "org.spongepowered.asm", "net.fabricmc.loader",
    }

    for frame in stack_trace:
        # Extract package path (before the last dot which is the class name)
        parts = frame.split("(")[0].strip()  # Remove source location
        # Get full class name
        m = suspect_re.match(parts)
        if not m:
            continue

        full_name = m.group(0)
        # Skip Minecraft/Java internals
        if any(full_name.startswith(p) for p in skip_prefixes):
            continue

        # Extract root package as mod identifier
        root_parts = full_name.split(".")
        # mod_name = root_parts[1] if len(root_parts) > 1 else root_parts[0]
        # Better: use first 2-3 segments as mod ID
        if len(root_parts) >= 2:
            mod_name = ".".join(root_parts[:2])
            mod_names[mod_name] = mod_names.get(mod_name, 0) + 1

    # Sort by frequency, most referenced first
    sorted_mods = sorted(mod_names.items(), key=lambda x: -x[1])
    return [{"package": name, "references": count} for name, count in sorted_mods[:10]]


def parse_crash_header(filepath: str) -> dict:
    """Lightweight parse — only header info (time, description)."""
    if not os.path.isfile(filepath):
        return {}

    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            lines = [next(f, "").rstrip() for _ in range(30)]
    except Exception:
        return {}

    info = {}
    for line in lines:
        if line.startswith("Time:"):
            info["time"] = line.replace("Time:", "").strip()
        elif line.startswith("Description:"):
            info["description"] = line.replace("Description:", "").strip()

    return info
