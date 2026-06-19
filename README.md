[English](READMEen.md) | **中文**

# mcctl — Minecraft 服务器 Mod 管理器
交流群：🐧940358918

AI 友好的命令行工具，管理 Minecraft 服务器 Mod。零依赖，JSON 输出。支持检测、更新、备份与恢复、崩溃报告阅读。

**你可以让你的AI终端直接调用，也可以双击.bat直接运行**

**目前仅支持Modrinth自动管理更新。非Modrinth的MOD可以使用注册mod的方式参与备份与恢复**

## 快速开始

```bash
# 无需安装，cd 进项目目录就能用
cd X:\CC\projects\MCMS

# 扫描服务器目录
python -m mcctl.cli scan "X:\SERVER\MOD管理\617版4.0服务端Mods"

# 或者双击 mcctl.bat 进入交互菜单
```

**前置要求：** Python 3.9+（只用标准库，不需要 pip install）。

## 命令一览

### 扫描与查看

```bash
# scan：检测加载器、MC 版本、Mod 数量
mcctl scan <服务器目录>
```

```bash
# list：列出所有 Mod，智能解析文件名提取名称和版本
mcctl mod list <服务器目录>
```

### 检查更新

```bash
# check-update：对 Modrinth API 检查所有 Mod 更新
mcctl mod check-update <服务器目录>
```

每个 Mod 输出 `outdated` 字段：`true`（过时）/ `false`（最新）/ `null`（无法验证，如 CurseForge 独占、版本号可疑等）。

### 包管理

```bash
# install：搜索 Modrinth → 下载 → 备份旧版 → 替换 → 写状态
mcctl mod install <服务器目录> <Mod名>

# update：更新单个 Mod
mcctl mod update <服务器目录> <Mod名>

# update：更新全部 Mod（跳过 regmod 和可疑匹配）
mcctl mod update <服务器目录>

# remove：模糊匹配 → 备份 → 删除 → 更新状态
mcctl mod remove <服务器目录> <Mod名>

# rollback：从备份恢复之前的版本
mcctl mod rollback <服务器目录> <Mod名> [版本号]

# backups：列出备份
mcctl mod backups <服务器目录> [Mod名]
```

### 登记本地 Mod

对于没上 Modrinth 的 Mod（自制 Mod、CurseForge 独占等）：

```bash
# 登记单个 Mod（模糊匹配文件名）
mcctl mod register <服务器目录> <Mod名>

# 一次性登记目录里所有未登记的 jar
mcctl mod register <服务器目录>
```

登记后的 Mod 进入 `mcctl_state.json` 的 `regmod` 分区。`update_all` 会自动跳过它们（自制 Mod 查 Modrinth 没意义）。但 `remove` / `rollback` / `backups` 对 regmod 同样有效。

### 导出更新报告

```bash
# report：检查所有 Mod 更新，输出 Markdown 报告并保存
mcctl mod report <服务器目录>
```

报告自动保存为 `<服务器目录所在文件夹>/mcctl_report.md`。四类分表：过时 / 可疑 / 未找到 / 最新。

### 崩溃分析

```bash
# crash list：列出所有崩溃报告
mcctl crash list <服务器目录>

# crash analyze：分析最新崩溃（错误类型、堆栈、可疑 Mod）
mcctl crash analyze <服务器目录>

# 分析指定崩溃报告
mcctl crash analyze <服务器目录> crash-2025-03-15_14.32.11-server.txt
```

## 状态与备份

所有写操作（install / update / remove / rollback）自动备份：

```
mods/
  _backup/
    fabric-api/
      0.92.2_fabric-api-0.92.2+1.20.1.jar
      0.92.9_fabric-api-0.92.9+1.20.1.jar
    lithium/
      0.11.3_lithium-fabric-mc1.20.1-0.11.3.jar
  fabric-api-0.92.9+1.20.1.jar
  mcctl_state.json   ← 记录已安装/已登记 Mod
```

`mcctl_state.json` 结构：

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

- `installed` — 通过 `mcctl mod install` 安装的 Mod（来自 Modrinth）
- `regmod` — 通过 `mcctl mod register` 登记的 Mod（本地/自制）

## Agent 调用方式

所有命令输出干净的 JSON 到 stdout，进度和日志走 stderr。AI Agent 可以直接调：

```bash
# Agent 直调示例
python -m mcctl.cli scan "X:\path\to\server" | python -c "import sys,json; ..."

# 人类用 bat 交互菜单
mcctl.bat
```

无需 MCP——标准 CLI + JSON 输出已经对 Agent 友好。

## 设计原则

- **CLI 优先** — 所有功能必须先通过命令行可用
- **JSON 优先** — 所有输出都是机器可解析的 JSON
- **安全优先** — 读后写，改前备份，删前备份
- **零依赖** — 纯 Python 标准库，不需要 pip、虚拟环境、配置文件
- **Agent 友好** — 同时面向 AI Agent 和人类用户设计
- **加载器无关** — 支持 Fabric / Forge / NeoForge / Quilt

## 架构

```
mcctl/
  cli.py        入口，argparse 路由
  scanner.py    服务器目录扫描
  utils.py      Mod 文件名解析
  modrinth.py   Modrinth API v2 客户端
  crash.py      崩溃报告分析
  packman.py    包管理引擎（install/update/remove/rollback/register）
```

## 已知限制

- CurseForge 独占的 Mod 在 Modrinth 搜不到（请用 `register` 登记）
- 版本比对会自动拦截跨项目误匹配，标记为 `outdated: null`
- 中文前缀文件名（如 `[动态环境]`）能解析但会丢失前缀部分

## 典型工作流

```bash
# 1. 先扫一眼
mcctl scan "X:\SERVER\MOD管理\t\617版4.0服务端Mods"

# 2. 登记所有未上户口的 Mod
mcctl mod register "X:\SERVER\MOD管理\t\617版4.0服务端Mods"

# 3. 检查更新
mcctl mod check-update "X:\SERVER\MOD管理\t\617版4.0服务端Mods"

# 4. 导出报告
mcctl mod report "X:\SERVER\MOD管理\t\617版4.0服务端Mods"

# 5. 更新过时的 Mod
mcctl mod update "X:\SERVER\MOD管理\t\617版4.0服务端Mods"
```
