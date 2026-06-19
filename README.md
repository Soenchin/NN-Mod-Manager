# mcctl — Minecraft Server Mod Manager

AI-friendly CLI tool for managing Minecraft server mods. Zero dependencies, JSON output.

## Quick Start

```bash
# No install needed. Just cd into the project.
cd X:\CC\projects\MCMS

# Scan a server directory
python -m mcctl.cli scan "X:\SERVER\MOD管理\617版4.0服务端Mods"

# Or double-click mcctl.bat for an interactive menu
```

**Requirements:** Python 3.9+ (stdlib only — no pip install needed).

## Commands

### Scan & Inspect

```bash
# Scan: detect loader, MC version, mod count
mcctl scan <server_dir>
```

```bash
# List: show all mods with parsed name & version
mcctl mod list <server_dir>
```

### Check Updates

```bash
# Check all mods against Modrinth API
mcctl mod check-update <server_dir>
```

Output JSON with `outdated: true/false/null` per mod. `null` means couldn't verify (offline mod, CurseForge exclusive, or suspicious version match).

### Package Management

```bash
# Install: search Modrinth -> download -> backup old -> write state
mcctl mod install <server_dir> <mod_name>

# Update single mod
mcctl mod update <server_dir> <mod_name>

# Update ALL mods (skips regmod & suspicious matches)
mcctl mod update <server_dir>

# Remove: fuzzy match -> backup -> delete -> update state
mcctl mod remove <server_dir> <mod_name>

# Rollback: restore previous version from backup
mcctl mod rollback <server_dir> <mod_name> [version]

# List backups
mcctl mod backups <server_dir> [mod_name]
```

### Register Local Mods

For mods not on Modrinth (custom mods, CurseForge exclusives):

```bash
# Register a single mod by fuzzy name
mcctl mod register <server_dir> <mod_name>

# Register ALL unregistered jars at once
mcctl mod register <server_dir>
```

Registered mods go into `mcctl_state.json[regmod]`. update_all skips them automatically (no point searching Modrinth for custom mods). remove / rollback / backups still work for all registered mods.

### Crash Analysis

```bash
# List all crash reports
mcctl crash list <server_dir>

# Analyze latest crash (shows error type, stack trace, suspected mods)
mcctl crash analyze <server_dir>

# Analyze specific crash report
mcctl crash analyze <server_dir> crash-2025-03-15_14.32.11-server.txt
```

## State & Backup

Every write operation (install, update, remove, rollback) auto-creates backups:

```
mods/
  _backup/
    fabric-api/
      0.92.2_fabric-api-0.92.2+1.20.1.jar
      0.92.9_fabric-api-0.92.9+1.20.1.jar
    lithium/
      0.11.3_lithium-fabric-mc1.20.1-0.11.3.jar
  fabric-api-0.92.9+1.20.1.jar
  mcctl_state.json   <- tracks what's installed/registered
```

`mcctl_state.json` structure:

```json
{
  "installed": {
    "fabric-api": {
      "version": "0.92.9",
      "slug": "fabric-api",
      "project_id": "P7dR8mSH",
      "file": "fabric-api-0.92.9+1.20.1.jar",
      "installed_at": "2026-06-19T12:00:00"
    }
  },
  "regmod": {
    "mymod": {
      "version": "1.0",
      "slug": "mymod",
      "project_id": "",
      "file": "mymod-1.0.jar",
      "installed_at": "2026-06-19T12:00:00"
    }
  }
}
```

- `installed` — mods installed via `mcctl mod install` (from Modrinth)
- `regmod` — mods registered via `mcctl mod register` (local/custom mods)

## Agent Usage

All commands output clean JSON to stdout. Progress/log messages go to stderr.

```bash
# AI Agent can directly call:
python -m mcctl.cli scan "X:\path\to\server" | python -c "import sys,json; ..."

# Or use the bat menu for human interaction
mcctl.bat
```

No MCP required — standard CLI with JSON output is already Agent-friendly.

## Design Principles

- **CLI First** — Every feature works via command line before any other interface.
- **JSON First** — All output is machine-parseable JSON.
- **Safety First** — Read before write, backup before modify, never delete without backup.
- **Zero Dependencies** — Pure Python stdlib. No pip, no venv, no config needed.
- **Agent Friendly** — Designed for AI agents and humans alike.
- **Mod Loader Agnostic** — Works with Fabric, Forge, NeoForge, Quilt.

## Architecture

```
mcctl/
  cli.py        Entry point, argparse routing
  scanner.py    Server directory scanning
  utils.py      Mod filename parser
  modrinth.py   Modrinth API v2 client
  crash.py      Crash report analyzer
  packman.py    Package manager (install/update/remove/rollback/register)
```

## Known Limitations

- CurseForge-exclusive mods can't be found via Modrinth search (use `register` instead)
- Version comparison may flag suspicious cross-project matches as `outdated: null`
- Chinese-prefixed filenames (e.g., `[动态环境]`) are handled but may lose the prefix in parsing
