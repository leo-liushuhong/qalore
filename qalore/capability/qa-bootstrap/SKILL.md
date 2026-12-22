---
name: qa-bootstrap
description: >
  qalore 移植与维护。由 qalore 调用，不参与测试任务路由。
  首次移植由仓库根目录的 qalore-bootstrap.md 种子指令完成（不依赖本 capability）；
  本 capability 负责挂载后的维护：增量升级、缺失工具补装、凭证引导、版本三元组校验。
  不产生测试产物。
practices_min_version: "2026-11-19-v2"
---

# qa-bootstrap：qalore 移植与维护

## 职责边界

| 阶段 | 执行者 | 入口 |
|------|--------|------|
| 首次移植（自举） | 任意 agent | 仓库根 `qalore-bootstrap.md` 种子指令（自包含，不依赖 skill） |
| 挂载后维护 | 本 capability | 用户说「升级 qalore / 补装工具 / 检查移植状态」时触发 |

本 capability **不重复**种子指令的 7 步——只做挂载后的增量维护。

## 前置说明

| 变量 | 来源 | fallback |
|------|------|---------|
| `{practices_path}` | `~/.dsh/qalore-config.json` | 停止，提示先跑种子指令 |
| 仓库根路径 | 用户提供或 config 推断 | 停止，向用户确认 |

## 维护操作

### 1. 升级（幂等）

```
1. 读 {仓库根}/qalore.manifest.json 的 version_lock
2. 比对本地 practices/index.json 的 version + audit 依赖图对齐版本
3. manifest 版本 > 本地版本 → 升级：
   a. 重新挂载 skill（复制 qalore/ 到 skill_dir）
   b. 同步 practices + audit
   c. 同步分发物文件（story-template/ + qalore-bootstrap.md + qalore.manifest.json + agents.json + README.md + README.html）—— 保证自举安装入口、分发清单、agent 适配器、使用说明与 skill/practices 同版本，不滞后
   d. 运行 verify-contracts.py 校验（第 7 项 index 版本一致 + 第 11 项 audit 对齐）
   e. 补齐缺失工具（见下方「补装工具」）
4. manifest 版本 == 本地版本 → 报告「已是最新」，不动作
```

### 2. 补装工具

```
1. 读 practices/contracts.json 的 external_tools
2. 逐工具探测（复用网关依赖体检语义）
3. 缺失 → 按 install_hint 安装；MCP → 运行 practices/tools/gen-mcp-config.py 生成配置
4. 输出「工具就绪度报告」
```

### 3. 凭证引导

```
1. 读 manifest.requires_user_credentials
2. 逐项检查是否已填（MCP 配置 / lark-cli keychain）
3. 未填 → 输出「待填凭证清单」，引导用户填，不代填、不现编
```

### 4. 移植状态体检

```
输出：
【qalore 移植状态】
agent 类型 / 能力分级 / skill 版本 / practices 版本 / audit 对齐版本 /
工具就绪度 / 待填凭证 / 机器校验结果
```


### 5. 发布（同步回 git）

触发：用户说「同步到 git / 发布 / 更新测试模型并同步回 git / 一个指令同步」。

**前置事实（DSH 环境，免二次同步）**：dsh app（GUI）与 dsh cli（Multica/命令行）共享同一 `~/.dsh`。skill 唯一真源 = `~/.dsh/skills/qalore/` + `~/.dsh/skills/qalore-audit/`；数据唯一真源 = `~/.dsh/qalore-config.json` 指向的 `practices_path` / `audit_path`。**不存在第二份安装，无需 app/cli 二次同步**——只同步「唯一真源 → git」。

**同步通道（本机无 git.exe）**：走 GitHub Contents API（`https://api.github.com/repos/{owner}/{repo}/contents/{path}`），凭证 = `{repo_root}/.github-token`（Bearer token，需 repo 权限）。需 VPN + 有网络的环境（本机 pwsh/python 沙箱无网络，用 cua_run_code 或浏览器 fetch）。

**发布入口（GitHub Pages）**：仓库已启用 GitHub Pages（source = main 根），`README.html` 渲染版 URL = `https://leo-liushuhong.github.io/qalore/README.html`。`README.md` 顶部须保留「📄 图文版页面」切换声明指向该 URL——GitHub 里点 `README.html` 只显示源码，用户靠该链接看到渲染版页面。若 Pages 失效（返回 404），用 `POST /repos/leo-liushuhong/qalore/pages`（body `{"source":{"branch":"main","path":"/"}}`）重新启用。

**文件映射**：
| 源 | 目标仓库 | 目标路径 |
|----|---------|---------|
| `~/.dsh/skills/qalore/**`（排除 .DS_Store） | qalore.git | `qalore/**` |
| `{practices_path}/**`（排除 `{企业}/`、.DS_Store，见 .gitignore） | qalore.git | `practices/**` |
| `{repo_root}/` 分发物（manifest/bootstrap/agents/README.md/README.html/.gitignore/story-template/） | qalore.git | 仓库根 |
| `{audit_path}/qalore-audit/**` + `qalore-audit-design-philosophy.md` + `README.md` | audit.git | 同路径 |

**步骤（一条指令 = 跑脚本 + 校验）**：
1. 跑 `verify-contracts.py` 确认 21 项全绿（同步前机器一致性门槛）
2. 更新 `qalore.manifest.json` 的 `version_lock` 三元组 = 当前 practices `version`
2.5 README.md 有变更时，跑 `{repo_root}/tools/render-readme.mjs` 重新生成 README.html（派生，不手改）
3. 跑 `{repo_root}/tools/sync-to-github.mjs`（或等价 API 逻辑）推送到 qalore.git + audit.git
4. 校验：回读远程 `version_lock` / `practices/index.json` version / audit 依赖图「对齐版本」，三者 == 当前 version

**同步语义（防误判）**：脚本是 **content-diff**——只有内容实际变化的文件才产生新 commit；内容未变的分发物（`story-template/`、`agents.json`、`.gitignore` 等版本稳定文件）保留原 commit，不会强行重推。判断「是否该更新」看**内容本身是否漂移**，不是看 commit 时间。`README.html` 是 `README.md` 的**派生渲染**（`render-readme.mjs` 生成），README.md 变更 → 重跑渲染 → 两者同步，**永不手改 HTML**。

> **约束**：更新测试模型不得只同步核心内容（skill/practices/audit），分发物（README/HTML/manifest/bootstrap/agents/story-template）必须一并同步更新，否则分发物滞后于核心内容；`README.html` 由 `render-readme.mjs` 从 README.md 派生，不手改；企业级 practices（`practices/{企业}/`）+ story/ + secrets 恒不 git。

## 约束

- **不现编凭证**：飞书 appSecret / 云效 token / figma token 一律由用户填，本 capability 只引导
- **不破坏业务**：升级只动 skill + practices + audit，不触碰 story 业务数据
- **版本三元组**：skill / practices / audit 对齐版本必须一致，不一致先修复再报告

## practices 文件

- `practices/contracts.json`（external_tools 探测 + install_hint）
- `practices/index.json`（版本比对）
- `practices/tools/gen-mcp-config.py`（MCP 配置生成）
