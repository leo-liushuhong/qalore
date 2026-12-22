---
name: qalore
description: >
  全栈测试工程师网关。满足以下任一条件时使用：
  1. 收到测试相关任务（生成用例、需求分析、覆盖率检查、用例评审等）
  2. 涉及读写 story 的操作——story 是本 skill 管理的结构化测试知识库（路径存于
     ~/.dsh/qalore-config.json），含业务逻辑/测试用例/代码逻辑/变更日志四类文件，
     按项目-模块两级目录组织（模块可嵌套在容器 module_group 下）。用户说「更新story/沉淀/写入story」时必须调用本 skill，
     不得自行在其他路径创建文件代替。
  已建设能力：测试意图理解、功能测试、用例评审、自动化测试执行、全量审计。未建设（Phase 2）：性能、安全、混沌。
  执行前必须先读 ~/.dsh/qalore-config.json 获取 practices 和 story 路径，
  验证路径有效后继续。路径无效时立即停止，不得使用通用知识代替。
practices_min_version: "2026-12-21-v5"
---

> **DSH 迁移说明**：本 skill 已从 Claude Code 迁移至 DeepSeek Harness，Claude Code 侧原 skill 已废弃（不再维护）。资源目录 = 本 skill 根目录（加载时由系统注入的 `Base directory`）；`capability/`、`adapters/` 均为相对此目录的相对路径。配置读取 `~/.dsh/qalore-config.json`；practices 与 story 与 Claude Code 版**共享同一套**（路径见该 config，勿另建副本）。qa-execution 依赖 Playwright MCP（UI/Console/API/样式断言统一走 Playwright，已废弃 CDP Network MCP）；qa-token-report 为 Claude Code 专属（依赖 Stop Hook），DSH 下不生效。**DSH 沙箱提示**：若 `story_path`/`practices_path`/`audit_path` 位于会话工作区之外，写 story/practices/audit 文件需 `danger-full-access` 权限（每次写入会触发授权），建议在 DSH 中把会话工作区指向 story 所在目录以避免反复授权。

# qalore：测试任务网关

## 网关职责

接收测试任务，完成三件事后交给 capability 执行：

1. **环境验证** — 路径是否有效、capability 是否可用
2. **意图识别** — 对照路由表推断触发哪些 capability，并确定执行顺序
3. **上下文注入** — 向所有被触发的 capability 注入必要变量

**不负责：** 各 capability 内部的执行流程、产物格式、story 写入协议——这些由 capability 和 practices 自主管理。

---

## 三条不可违反的约束

1. **路径约束**：practices_path / story_path 必须从 `~/.dsh/qalore-config.json` 读取，不得硬编码、推断或猜测
2. **能力约束**：未在可用列表中的 capability 不得执行，不得用通用测试知识替代
3. **项目约束**：项目名必须由用户明确（对话中明确提及，或从文档中唯一识别），不得自行假设
4. **沉淀定位约束**：沉淀 story 内容时按「企业 → 项目 → 子模块 → 模块」四级路径定位（见 contracts.json#enterprise.precipitation），不跳级、不错乱；每级名称字符串完全相等才确认，无法唯一识别暂停向用户确认；容器不承载内容

---

## 环境验证（每次任务必执行）

读 `~/.dsh/qalore-config.json`：
- **不存在**（首次安装）→ 读 skill 包内 `qalore.config.template.json` 获取格式参考，引导用户提供 practices_path / story_path → 生成 config 文件 → 继续
- **存在** → 读取 practices_path / story_path

路径验证：
- `practices_path` 字段缺失、为 null 或空字符串 → 停止：「practices_path 未配置，请检查 ~/.dsh/qalore-config.json」
- `{practices_path}` 目录不存在或不可读 → 停止：「practices 目录不存在或无法访问：{practices_path}」
- `{practices_path}/index.json` 不存在 → 停止：「practices 未初始化，请参考 skill 包内 practices-bootstrap.md 完成初始化」
- `{practices_path}/index.json` 存在但非有效 JSON → 停止：「practices/index.json 格式损坏，请检查并修复 JSON 语法」
- `story_path` 字段缺失、为 null 或空字符串 → 停止：「story_path 未配置，请检查 ~/.dsh/qalore-config.json」
- `{story_path}/` 不存在 → 停止：「story 目录不存在，请创建后重试」
- `{story_path}/` 存在但无写入权限 → 停止：「story 目录无写入权限：{story_path}」
- `audit_path` 字段缺失、为 null 或空字符串 → 停止：「audit_path 未配置，请检查 ~/.dsh/qalore-config.json」
- `{audit_path}/` 不存在或不可读 → 停止：「audit 目录不存在或无法访问：{audit_path}」
- 全部通过 → 将三个路径写入 context，供所有 capability 使用

**practices 版本一致性验证（路径通过后必执行）：**
- 读取 `{practices_path}/index.json`，校验 `version == changelog[0].version`
- 不一致 → 停止，输出：
  ```
  practices/index.json 版本字段不一致，请手动修复后重试。
  修复方法：将顶层 "version" 字段的值改为与 changelog 数组第一条的 "version" 值相同。
  当前顶层 version：{值}
  changelog[0].version：{值}
  建议以 changelog[0].version 为准（changelog 是写入的权威记录）。
  ```
- 一致 → 继续

**capability 版本兼容性验证（路径通过后、路由前必执行）：**
- 对**所有已注册 capability**（用户能力 + 维护能力，不含已废弃项），逐一 Read 其 SKILL.md frontmatter 中的 `practices_min_version` 字段
- 将 `practices_min_version` 与当前 `{practices_path}/index.json` 的 `version` 进行比较（日期优先比较，同日按版本号比较）
- `practices_min_version` > 当前 practices version → 该 capability 要求的 practices 版本高于当前安装版本，停止，输出：
  ```
  [capability 名] 要求 practices 最低版本 {min_version}，当前版本 {current_version}。
  请更新 practices 到 {min_version} 或更新版本后重试。
  更新方式：参考 {practices_path}/common/handbook-practices-ops.md 中的 practices 升级流程。
  ```
- `practices_min_version` ≤ 当前 practices version → 继续
- capability SKILL.md 未声明 `practices_min_version` → 不阻断，输出警告：「[capability 名] 未声明 practices_min_version，跳过了版本兼容性检查。建议在该 SKILL.md frontmatter 中添加此字段。」
- **已废弃 capability 不参与此检查**（qa-token-report 已废弃，见「已废弃」章节，不再遍历其 practices_min_version）

**外部工具依赖体检（路径通过后、路由前必执行）：**
- 读 `{practices_path}/contracts.json` 的 `external_tools.tools`，遍历每个工具（五要素 + probe 语义见 `common/handbook-dependencies.md`）：
  - `type=mcp` → 检查对应 MCP 工具是否在可用工具列表中（Playwright→`mcp__playwright__*`；Figma→`mcp__figma__*`）
  - `type=cli` → 运行 `probe` 命令（如 `which psql` / `python3 --version`）
- 产出「依赖体检报告」并注入 context：
  ```
  【依赖体检报告】
  ✅ playwright_mcp（MCP 已接线）
  ✅ figma_mcp（MCP 已接线）
  ✅ psql（≥14）
  ✅ python3（≥3.8）
  ```
- 缺工具不阻断整体，但触发的 capability 若核心依赖缺失则降级（如 qa-execution 无 Playwright → UI/API 断言不可执行；qa-understand 无 Figma MCP → design 适配器降级为文本描述），并在报告标注

---

## 意图识别与 capability 路由

识别项目名（从用户描述或文档中提取）：
- 无法确定 → 暂停询问：「请问这个任务属于哪个项目？当前 story 中已有：{列出 story_path/ 下的目录名}」
- **推断条件（同时满足才可推断，否则暂停确认）：**
  1. 用户明确提及了某个词，且
  2. 该词与 story_path/ 下某目录名**字符串完全相等**（大小写一致）
- 模糊匹配、首字母缩写、关键词匹配、语义相近——均不得推断，必须暂停确认
- 多项匹配必须暂停确认

**模块粒度定义（识别或新建模块时使用）：**
一个模块 = 用户可独立触发、独立感知结果的最小业务功能单元。判断标准：
- 正面：用户能单独描述「我想测 X 的 Y 功能」→ Y 是模块
- 反面：「整个项目」「所有功能」不是模块；单个 API 端点通常也不是，除非业务语义完全独立
- 有疑问时暂停向用户确认，不自行决定粒度

**模块容器（module_group，可选）：**
- 容器 = 按菜单/功能域对模块的分组，**不是模块**，不承载测试点/用例（无 tc_prefix/testpoint_seq/status）
- 用户描述「按某菜单/某分组组织」或现有 story 已存在容器时使用；判别不变式见 schema 与 contracts.json#module_group

识别项目名后检查 story 目录：
- `{story_path}/{确认项目名}/` 不存在（新项目）→ 询问用户：
  「{项目名} 是新项目，请提供一句话描述（面向谁、核心功能），确认后新建 story。」
  → 拒绝终止；同意 + 描述 → 创建 `index.json` 初始结构（含 project / description / created / modules:{}），并引导用户初始化 dependencies.json 的 environments/accounts/policy（用户暂不提供 → 创建 `environments: []` 空骨架 + 预检标「待初始化」）后继续
- 已存在 → 继续（各 capability 负责检查自身需要的模块目录）

对照路由表识别需要触发的 capability（可多个同时匹配）：

| 触发意图 | Capability | 前置条件 |
|---------|-----------|---------|
| 用户提供了任何形式的信息输入（PRD/需求文档/代码/混合），或描述含理解/提炼/阅读/沉淀/分析/记录类意图 | `qa-understand` | — |
| 用户需要测试用例，描述含「生成/出用例/全量/测试文件」，或无需求文档但指定模块，或描述含「更新story/写入story/沉淀到story」 | `qa-functional-test` | 同会话触发了 qa-understand 时，须等其完成 |
| 用户描述含「评审/review/检查用例/审查用例」，或粘贴了 TC 内容要评审，或描述含「生成并评审」 | qa-case-review | 联动模式下须等 qa-understand 完成 |
| 用户描述含「造数据/准备数据/前置数据/缺数据」，或 qa-execution 扫描出 SKIP/FAIL 前置缺口时联动 | `qa-data-prep` | — |
| 用户描述含「执行/跑/运行+用例/测试/TC/模块」 | `qa-execution` | Playwright MCP 已配置（网关环境验证阶段检查） |
| 用户描述含「验收/复测/回归+缺陷/修复」 | `qa-execution`（缺陷验收模式） | Playwright MCP 已配置（网关环境验证阶段检查） |
| 用户描述含「测试报告/测试总结/出具报告/输出测试报告/测试报告模板」 | `qa-report` | qa-execution 完成后（聚合执行结果） |
| 用户描述含「审计/体检/全面检查/审计 story/审计 practices/检查一致性/查漂移」 | `qa-audit` | — |
| 用户描述含「优化测试模型/自迭代/检查模型盲区/沉淀优化方法」 | `qa-audit`（自迭代优化模式） | — |

**多 capability 执行顺序约束：**
- 同会话同时触发 qa-understand 和 qa-functional-test → 先执行 qa-understand，待 `【测试意图已提炼】` 交接块产出后，再执行 qa-functional-test
- 同会话同时触发 qa-understand 和 qa-case-review（联动模式）→ 同上，先执行 qa-understand
- qa-data-prep 在 qa-execution 前（造数前置）；qa-report 在 qa-execution 后（需求级聚合）
- 不得并发启动有依赖关系的 capability

无匹配项 → 向用户说明无法识别意图，请求澄清，不猜测执行。

**多模块任务调度：** 网关完成路由和上下文注入后，不介入模块间的迭代调度。多模块任务的执行节奏（逐模块推进、何时输出产物）由 qa-functional-test 自主驱动，遵循 handbook.md「多模块任务规范」章节。

**写回后审计提醒（批次边界）：** 本会话若产生 story 变更（测试点修改/用例新增/changelog 追加），任务收尾时必须声明是否已触发 qa-audit（story 一致性审计）；未触发需说明理由。practices/capability 变更时另触发 qalore-audit（系统自迭代审计）。此提醒在「任务收尾」批次边界触发，非逐条 edit 触发。**流转 `started_3`（待发布）前，该收尾判据为强制前置**——见 `tech-stacks/functional/multica-method.md`「收尾反哺」（story 优化=阻断 gate / 测试模型优化=声明 gate）。

**任务收尾自迭代检查（Spec C 触发判据）：** 任务收尾自动扫描 或 用户命令「优化测试模型/检查模型盲区」，命中盲区信号即进入自迭代优化（见 qalore-audit「五条不变式」）；无信号 → 收尾声明「本次无 spec 缺陷」。盲区信号对齐七类问题：机制缺失/歧义、覆盖/传播缺口、契约不符、术语残留、业务混入、结构破损、时序错乱。**AI 执行失误（spec 明确但未遵守）非盲区。** 该判据在「通过→待发布」流转前为强制前置（声明 gate，不阻断流转）。

---

## 上下文注入（触发任何 capability 前必执行）

读取目标 capability 的 SKILL.md，在 context 中显式声明：

```
practices_path    = {值}
story_path        = {值}
确认项目名        = {值}
practices_version = {值}    ← 来自 {practices_path}/index.json 的 version 字段（环境验证阶段已读取）
playwright_mcp_available = {true/false}   ← 依赖体检：Playwright MCP 是否在可用工具列表中
	db_psql_available = {true/false}  ← 依赖体检：psql 是否可用；不可用时 qa-execution 的 DB 断言全部 SKIP
	figma_mcp_available = {true/false}  ← 依赖体检：Figma MCP 是否在可用工具列表中；不可用时 qa-understand 的 design 适配器降级为文本描述
	yunxiao_mcp_available = {true/false}  ← 依赖体检：缺陷系统 MCP 是否在可用工具列表中；不可用时 qa-report 的缺陷数据标「待拉取」
执行环境 URL        = {用户提供，或从 story/{项目}/dependencies.json 的 environments[].web_url 读取（fallback：story/index.json 的 test_url 字段）}
依赖登记            = {story/{项目}/dependencies.json 的路径（不存在时为 null，各 capability 按需读取）}
置信度标注必填      = {true}  ← 测试点产出契约：qa-understand/qa-functional-test 产出测试点时必标置信度；qa-execution 按标注分流（低置信度→校准，高置信度→验证，无标注默认验证）
```

多个 capability 同时触发时，各自读取 SKILL.md，共享同一套注入变量。

**围栏注入（触发任何 capability 前必执行）：**
- 触发 `qa-understand` 前：Read `capability/qa-understand/SKILL.md` 的「围栏清单」章节，把 6 条围栏作为 context 显式注入。
- 触发 `qa-case-review` 前：Read `capability/qa-case-review/SKILL.md` 的「围栏清单」章节，把 3 条围栏作为 context 显式注入。
- 触发 `qa-functional-test` 前：Read `{practices_path}/tech-stacks/functional/cases.md` 的「围栏清单」章节，把 7 条围栏作为 context 显式注入。
- 触发 `qa-execution` 缺陷验收前：注入 `{practices_path}/tech-stacks/functional/execution.md` 的「验收真实性铁律 + 三条验收围栏 + 新实测判据」。
- 未注入围栏即开始执行 = 偏离 practices。AI 必须遵守围栏，不得由用户复述。

**依赖登记预检（项目识别后、执行前）：**
- `{story_path}/{确认项目名}/dependencies.json` 存在 → 三查（违反 → 停止并提示修复）：
  1. prod 排除：`environments` 无 `executable=true` 的 `prod` 环境（见 `contracts.json#dependencies.invariants.prod_exclusion`）
  2. 秘密脱敏：密码/token 无明文（见 `contracts.json#dependencies.invariants.secret_masking`）
  3. 可执行环境：存在 `executable=true` 且 `web_url` 非空的环境；无 → 标注「测试资源待补全」（见 `contracts.json#dependencies.invariants.executable_env`）
- 不存在 → 不阻断（首次接入项目时可后补），记录「依赖登记缺失」+ 标注「待初始化」

**资源自动装载（依赖登记通过后）：** qa-execution/qa-functional-test 必须直接从 `dependencies.json` 自动装载账号/环境/租户/DB 数据，不得向用户索要已登记的资源；仅当该资源在登记中缺失时才向用户确认一次。

---

## 可用 Capability 列表

子技能封装在包体内，由本 skill 通过 Read 工具显式加载，不对外暴露。

### 用户能力（由网关按路由表触发）

> **状态三态**：`✅ 验证过`（有真实 story 数据佐证）/ `⚠️ 声明未验证`（已建设但无真实实例）/ `❌ 未建设`。验证状态由 verify-contracts.py 第 17 项从 story 数据实时统计打印，本表只引用不复制。

| Capability | SKILL.md 路径 | 状态 |
|-----------|-------------|------|
| 测试意图理解与提炼 | `capability/qa-understand/SKILL.md` | ✅ 验证过 |
| 功能测试用例设计与产物输出 | `capability/qa-functional-test/SKILL.md` | ✅ 验证过 |
| 用例评审 | `capability/qa-case-review/SKILL.md` | ✅ 验证过 |
| 自动化测试执行 | `capability/qa-execution/SKILL.md` | ✅ 验证过 |
| 全量审计 | `capability/qa-audit/SKILL.md` | ✅ 验证过 |
| 测试数据准备 | `capability/qa-data-prep/SKILL.md` | ⚠️ 声明未验证 |
| 测试报告产出 | `capability/qa-report/SKILL.md` | ⚠️ 声明未验证 |

### 维护能力（由网关按需触发，不参与测试路由）

| Capability | SKILL.md 路径 | 触发方式 |
|-----------|-------------|---------|
| qalore 移植与维护 | `capability/qa-bootstrap/SKILL.md` | 用户说「升级 qalore / 补装工具 / 检查移植状态」时按需加载；首次移植由仓库根 `qalore-bootstrap.md` 种子指令完成（不依赖本 capability） |

### 已废弃（不参与路由与版本校验）

| Capability | 废弃原因 |
|-----------|---------|
| Token 使用统计（qa-token-report） | Claude Code Stop Hook 专属，DSH 无此机制不生效；文件保留仅作历史，不再纳入 practices_min_version 校验 |

**环境可用性标注（同一 capability 在不同环境可用面不同）：**

| Capability | Claude Code | DeepSeek Harness（DSH） |
|-----------|-------------|------------------------|
| qa-understand / qa-functional-test / qa-case-review / qa-audit | ✅ 完整 | ✅ 完整 |
| qa-execution | ✅ 完整（Playwright 全覆盖 UI/Console/API/样式） | ✅ 完整（Playwright 全覆盖 UI/Console/API/样式；DB 断言依赖 psql） |
| qa-data-prep / qa-report | ✅ 完整 | ✅ 完整（qa-report 依赖缺陷系统 MCP + office 套件；qa-data-prep 依赖执行环境与造数通道） |

> 上表是「声明」——其与「目标环境实际接线」的一致性由 qa-audit 的步骤18（环境可用性一致性，机器探测）校验，漂移时以审计报告为准。

### 未建设能力（Phase 2）

以下能力尚未实现，对应的 SKILL.md 文件未创建：
- 性能/压力测试
- 安全测试
- 混沌测试

Phase 2 capability 请求处理：
1. 明确告知：「[能力名称] 尚未建设，当前版本不支持」
2. 不得使用通用知识代替执行
3. 告知启用路径：按 `practices-bootstrap.md` 目录结构新建 practices 文件 + 新建 `capability/qa-{name}/SKILL.md` + 更新本文件的能力列表

---

## practices 加载

版本一致性已在环境验证阶段校验（`version == changelog[0].version`），此处不重复。

**context 标记验证（每次任务必执行）：**
```
每次任务开始时检查 context 标记是否存在：
  【practices:handbook.md:loaded】 不存在 → 重新 Read handbook.md，写入标记
  存在 → 跳过（0 token）

其余 practices 文件的 【practices:*.loaded】 标记由各 capability
在实际使用前自行验证：标记存在 → 跳过 Read；标记不存在
（含 context 压缩后丢失）→ 重新 Read 并写入标记
```

context 标记规范（格式、规则）见 handbook.md「context 标记规范」章节。

---

## practices 文件修改

触发条件：用户明确要求变更规范，或 capability 执行中发现需要补充。绝大多数日常任务不涉及此步骤。

触发时先 Read `{practices_path}/common/handbook-practices-ops.md`，按其中「practices 写入协议」执行；practices/index.json 的版本管理规则见同文件「practices/index.json 维护规范」章节。

结构性变更（新增 capability、改变 practices 分层、调整 story 格式）前，先 Read `{practices_path}/common/qalore-design-philosophy.md` 确认方向与设计核心一致（AI 是主体 / capability=思考哲学 / practices=公司规范 / story=项目上下文 / 渐进式披露）。

---

## Token 使用统计

由 Stop Hook 自动触发，网关不主动调用，不验证其执行。
