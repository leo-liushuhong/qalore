---
name: qa-execution
description: >
  自动化测试执行。读取 TC 文件中的断言规则，通过 Playwright MCP
  在浏览器中逐条执行（UI/Console/API/样式断言统一走 Playwright，废弃 CDP Network MCP），产出执行报告。不修改 TC 文件。
practices_min_version: "2026-12-21-v5"
---

# qa-execution：自动化测试执行

## 前置说明

| 变量 | 来源 | fallback |
|------|------|---------|
| `{practices_path}` | qalore 注入 | 自动恢复：读 `~/.dsh/qalore-config.json` 重建 context |
| `{story_path}` | qalore 注入 | 自动恢复：读 `~/.dsh/qalore-config.json` 重建 context |
| `{确认项目名}` | qalore 注入 | 暂停，向用户重新确认 |
| `{执行环境 URL}` | qalore 注入 | 暂停，向用户确认 |

## 触发条件

用户描述含「执行/跑/运行 + 用例/测试/TC/模块」之一（用例执行模式），或「验收/复测/回归 + 缺陷/修复」（缺陷验收模式）。

## 前置依赖

- **Playwright MCP**：必须已配置（UI/Console/API/样式断言统一走 Playwright），由网关依赖体检检查
- **依赖登记**：读取 `{story_path}/{项目}/dependencies.json`（存在时），获取执行环境/测试账号/DB；不存在 → 依赖资源的测试点降级为 SKIP
- **DB 断言**：`db_psql_available=true`（网关注入）才可执行；false → DB 断言全部 SKIP
- **TC 文件含断言规则**：无断言规则 → SKIP + 提示「请通过 qa-functional-test 更新 TC」
- **执行环境准备**：执行前显式声明浏览器上下文隔离策略——新建 isolatedContext 避免与其它会话窗口冲突；按 URL pattern 定位页面而非固定索引（contexts 索引会漂移）；目标应用在 iframe 内时通过 frame 定位。前置缺口（SKIP/FAIL 缺数据）时联动 qa-data-prep 造数

## 执行流程

```
1. 解析用户意图，确定执行范围：
   - 全部模块 → 遍历 story/{项目}/ 下所有叶子模块目录（递归展开 module_group 的 sub_modules）
   - 单模块 → 仅该模块
   - 单条 TC → 仅该 TC
   - 指定优先级 → 仅执行匹配优先级的 TC

1.5 状态流转（按「任务类型」肯定式枚举判别）：执行前读当前 issue 的「任务类型」属性——`🐞缺陷` 走缺陷状态机（见「缺陷验收模式」）；`📂需求`/`🧪测试`/`🔧任务` 走需求测试流转：进入执行前流转 `qa`（测试中），执行完成后按「需求流转条件」流转：无 SKIP + 无 FAIL + 无缺陷 → 先完成「收尾反哺」（story 优化阻断 gate + 测试模型优化声明 gate，见 `multica-method.md`「收尾反哺」）再流转 `started_3`（待发布）；有阻塞 → `blocked`+@负责人；无阻塞但未完成 → 继续 `qa`；`💬答疑` 不流转。见 `multica-method.md`「对象边界」+「需求测试流转」+「收尾反哺」。

2. 读取目标 TC 文件，提取所有含断言规则的用例

3. 按优先级排序执行（P0 → P1 → P2 → P3）

4. 装载测试资源（执行前）：
   - 从 dependencies.json 装载执行资源（环境/账号/DB/档位），边界与降级见 handbook.md「执行期资源装载」
   - 环境导航、账号鉴权、DB 连接、档位切换的具体动作依据执行上下文自主完成
   - UI 测试登录态：按企业规范装载（见 contracts.json#enterprise.login_state + practices/{企业}/login-state.md）——token 有效注入 session 绕过登录；缺失/过期用密码重登刷新并原子写回；未登记账号仅会话/任务级临时缓存、单任务结束丢弃
   - 装载失败的资源相关断言 → SKIP + 原因（不现编资源/凭证）

4.5 解析元素定位 + 选择器存在性快照：
   - 测试点选择器参数若为 `@句柄` → 查 `story/{项目}/locators.json` 解析为真实选择器；解析失败 → 该测试点 SKIP + 「定位表缺句柄」原因
   - 对本次执行范围内全部选择器执行批量 `querySelector` 存在性探测，生成「选择器健康快照」
   - 同模块选择器失效率 ≥ 30%（阈值见 automation.md 漂移保护）→ 报「UI 结构变更」，不逐条 FAIL，进【待回写项】「依赖漂移」类型（定位表回写）

5. 逐条执行：
   a. 检查前置条件可满足性 → 不满足 → SKIP + 原因（SKIP 是待消除态：循环换通道 API/UI/E2E、换造数手段、换环境消除至客观无解，见 execution.md「循环至无 skip」；PASS/FAIL 终判由测试负责人，模型只汇报证据）
   b. 处理前置写 mock：仅执行「已确认」的写 mock 声明（见 contracts.json#dependencies.permission_shift_left）；未确认/未声明的写操作 → 机器拦截，不新增判断，不向用户重复确认
   c. 按测试步骤顺序执行操作（导航/点击/输入）
   c.5 通道轴选择（思考引导，非强制）：
      - 纯接口行为（业务码、字段校验、权限拒绝）→ 优先 API 直调（高效、稳定）
      - 交互反馈（弹窗、toast、高亮）、视觉样式 → 必须走 UI
      - 通道轴两入口是独立变量组合（见 cases.md 覆盖拓扑），逻辑先 API 验证、交互后 UI 验证
   d. 执行断言规则：
      - UI/样式断言 → Playwright MCP browser_evaluate（getComputedStyle / getBoundingClientRect 批量）
      - API 断言 → Playwright MCP browser_network_requests / browser_network_request（被动观察）；page.request.*（主动直调）
      - DB 断言 → psql 只读 SELECT（db-field-value / db-row-count，见 execution.md）
   e. 记录结果：PASS（实测值）/ FAIL（实测值 vs 预期值）/ SKIP（原因）

6. 输出执行报告

7. 输出【待沉淀】声明
```

## 断言类型速查

**UI 断言（Playwright MCP）：**

| 类型 | 示例 |
|------|------|
| `element-exists` | `element-exists(.primary-btn)` |
| `element-not-exists` | `element-not-exists(.primary-btn)` |
| `element-count` | `element-count(.item-label, 5)` |
| `element-text` | `element-text(.panel-title, "标题文本")` |
| `element-width` | `element-width(.side-panel, 380)` |
| `element-enabled` | `element-enabled(.submit-btn)` |
| `element-disabled` | `element-disabled(.submit-btn)` |
| `message-contains` | `message-contains("提示文案")`（仅限 toast，字段标签用 `element-text`） |
| `url-contains` | `url-contains("/login")` |

**Console 断言（Playwright MCP）：**

| 类型 | 示例 |
|------|------|
| `console-error-contains` | `console-error-contains("Uncaught TypeError")` |

**视觉样式断言（Playwright MCP）：**

| 类型 | 示例 |
|------|------|
| `element-color` | `element-color(.panel-title, "rgb(24,144,255)")` |
| `element-background-color` | `element-background-color(.content-card, "#fff")` |
| `element-font-size` | `element-font-size(.panel-title, 16)` |
| `element-font-family` | `element-font-family(.panel-title, "PingFang SC")` |
| `element-font-weight` | `element-font-weight(.panel-title, "700")` |
| `element-padding` | `element-padding(.content-card, "top", 12)` |
| `element-margin` | `element-margin(.content-card, "top", 8)` |
| `element-size` | `element-size(.side-panel, 380, 640)` |
| `element-position` | `element-position(.primary-btn, 100, 50)` |
| `element-border-radius` | `element-border-radius(.content-card, 8)` |

**API 断言（Playwright MCP）：**

| 类型 | 示例 |
|------|------|
| `api-status` | `api-status(/api/{resource}/.*/list, 200)` |
| `api-field-exists` | `api-field-exists(/api/{resource}/.*/list, "total")` |
| `api-field-value` | `api-field-value(/api/{resource}/.*/list, "data.records[0].{字段}", 9)`（支持嵌套路径，顶层字段向后兼容） |
| `network-contains` | `network-contains(/api/{resource}/list)` |
| `api-request-field-value` | `api-request-field-value(/api/{resource}/.*/create, "type", "draft")` |
| `api-code` | `api-code(/api/{resource}/.*/create, 2000)` |

**DB 断言（psql 只读 SELECT，需 db_psql_available=true；「连接」参数=表名，反查所属库装载连接信息，见 contracts.json#dependencies.db_connection_closure）：**

| 类型 | 示例 |
|------|------|
| `db-field-value` | `db-field-value({表}, {字段}, "{值}")` |
| `db-row-count` | `db-row-count({表}, "{条件}", {期望数})` |

完整定义和验证代码见 `{practices_path}/tech-stacks/functional/execution.md`。

## 执行报告格式

每次执行**覆盖写入** `{story_path}/{项目}/{容器链}/{模块}/{模块}-功能-执行报告.md`（**文件模式，默认**）。用户明确要求「不产生文件，对话里评审」时切换**对话模式**：结果仅在对话中呈现，不落盘任何文件。

```markdown
# {模块名} 执行报告
> 执行时间: {ISO 8601} | 工具: Playwright MCP | 环境: {id} {URL} | 账号: {角色} | 档位: {id}

| TC ID | 标题 | 结果 | 实测 |
|-------|------|------|------|
| TC-{PREFIX}-001 | 侧栏宽度 | PASS | 380px |
| TC-{PREFIX}-002 | 分组展示 | PASS | 分组A(8)/分组B(1) |
| TC-{PREFIX}-003 | 新建按钮 | PASS | 组件A显示/组件B隐藏 |
| TC-{PREFIX}-004 | 空输入校验 | PASS | "提示文案" |

汇总: 总 {n} | PASS {x} | FAIL {y} | SKIP {z} | 通过率 {x/(x+y) * 100}%（SKIP 不参与分母）
```

## 【待回写项】声明

执行中发现「测试点与实测不符」「端点漂移」「预期需修正」等情况时，执行报告末尾**必须**追加【待回写项】清单，作为回写 story 的可追踪来源：

```markdown
## 【待回写项】

| 文件 | 测试点/用例 ID | 问题 | 建议回写操作 |
|------|-------------|------|-------------|
| {模块}-功能-业务逻辑.md | assert-{PREFIX}-{seq} | 端点漂移：/api/{resource}/move 实测为 /api/{resource}/batch-move | 3.2 更新端点 |
| {模块}-功能-测试用例.md | TC-{PREFIX}-{seq} | 预期与实测不符：实际返回 code {码A} 而非 {码B} | 3.2 更新测试点 |
```

【待回写项】与【待沉淀】分离：【待沉淀】是本次执行产物的写入声明，【待回写项】是"本次执行暴露了 story 中哪些内容已过时、需后续任务回写"的追踪清单。二者都写入执行报告，但【待回写项】是**发现清单**，不直接修改 story 文件。

### 待回写项准入标准（7 类：3 确定性 + 4 探索性）

**准入标准（什么能进）：**

| 大类 | 类型 | 判据 | 证据要求 | 收益 |
|------|------|------|---------|------|
| 确定性（必须回写） | 测试点漂移 | 已有测试点实测 FAIL（实测值 ≠ 预期值） | 附实测值（API 响应 / trace / DB / 截图） | 短期 |
| 确定性 | 覆盖缺口 | 实测发现 story 无对应功能点/测试点 | 附新场景实测证据（端点/字段/行为） | 短期 |
| 确定性 | 依赖漂移 | 实测发现 dependencies.json 登记资源漂移（环境 URL 变/账号权限变/DB 结构变/档位增减/造数入口漂移） | 附实测漂移证据（新 URL/新边界/新结构） | 短期 |
| 探索性（判断是否沉淀） | 口径澄清 | 执行中确认的口径（story 仍模糊/待确认/矛盾） | 附执行确认证据（实测行为/确认记录） | 长期 |
| 探索性 | 边界补全 | 执行中发现的边界值/异常/组合场景（story 未覆盖） | 附新场景实测证据 | 长期 |
| 探索性 | 置信度更新 | 实测确认/推翻了既有假设 | 附实测证据 | 长期 |
| 探索性 | 执行经验 | 造数方法/前置依赖/易失败点（换项目不能复用的业务经验） | 附执行过程记录 | 长期 |

不满足判据（无实测证据的「疑似」）不得准入，降级为观察记录，不写入【待回写项】。

### 模型反哺信号（4 类，声明 gate）

执行/验收暴露的问题，按 4 类信号判断是否需优化测试模型（practices/capability），命中 → 触发 qalore-audit 自迭代（方向级方案供用户评审，不阻塞流转）：

| 信号 | 判据 |
|------|------|
| 七类盲区 | 机制缺失/歧义、覆盖/传播缺口、契约不符、术语残留、业务混入、结构破损、时序错乱 |
| 方法盲区 | 现有 capability 无法处理的场景/任务类型 |
| 反复返工 | 同一问题多次返工，说明 spec/方法有缺陷 |
| 可复用方法论 | **哲学19 判据**：本次摸索的方法换一个项目还能用 → 沉淀 spec；不能 → 归待回写项「执行经验」 |

**沉淀标准（怎么回流成 story）：**

| 类型 | 回写操作 | 执行者 |
|------|---------|--------|
| 测试点漂移 | 3.2 更新 / 3.3 删除 | 执行者直接回写（走 handbook「测试点变更规则」） |
| 覆盖缺口 | 3.1 新增 | 路由 qa-understand「实测反哺」子流程（理解→测试点→用例→收敛，实测为准，需求未覆盖以开发实现为准） |
| 依赖漂移 | 回写 dependencies.json 对应字段（environments/accounts/databases/device_profiles/data_fixtures.factory） | 执行者直接回写（走 handbook「依赖登记规范」） |
| 口径澄清 / 边界补全 / 置信度更新 / 执行经验 | 3.1 新增 / 3.2 更新 / 置信度标注更新 / 前置备注 | 执行者直接回写（走 handbook「测试点变更规则」+ story-formats「置信度标注」） |

**可信度标准（怎么保证真实）：**
- 每条绑定实测证据（具体端点/字段/值），不允许「推测」
- 覆盖缺口新增的测试点置信度标注「实测确认」
- 无实测证据 → 不沉淀

**入库标准（怎么符合 qalore 入库）：**
- 测试点格式：`[testpoint-{PREFIX}-{seq}] 【维度】对象·条件→预期 | upd:版本`
- 计数一致性：testpoint_seq = max+1，tc_count = grep 实际（见 handbook「计数一致性规范」）
- changelog 同步：3.1/3.2/3.3 均写 changelog
- 置信度标注必填

**测试点-用例同步闭环（强制）：**

回写测试点（3.1 新增 / 3.2 更新 / 3.3 删除）后，必须同步触发 qa-functional-test 增量处理，同步新增/更新/删除对应测试用例。禁止「改了测试点、不动用例」——verify-contracts.py 的「测试点-用例闭环」校验（用例数 ≥ 测试点数）在 story 变更后强制跑，未同步则阻断。

## 【待沉淀】声明

执行完成后输出：

```
【待沉淀】
| 文件 | 路径 | 操作 | 变更摘要 |
|------|------|------|---------|
| {模块}-功能-执行报告.md | {路径}/ | 覆盖写入 | {n} 条执行，PASS {x} / FAIL {y} / SKIP {z} |
```

## 自动化执行模式（无人值守）

宿主环境触发「自动化入口」（接收 `{执行范围}`：模块/优先级）时，按 `tech-stacks/functional/automation.md` 五条不变式执行：

- **幂等**：每次执行独立，跑前环境干净或只读 → 重复执行不累积脏状态
- **范围声明**：校验入口 `{执行范围}` 非空；执行只覆盖声明范围内用例，范围外用例不执行
- **只读安全**：只跑 `read-verify` 无副作用用例；含写 mock 的用例自动 SKIP（不执行有副作用用例）
- **漂移保护**：结构漂移（选择器失效）由「选择器存在性快照」前置捕获（见执行流程 4.5）；断言值漂移才按「同一 TC 连续 FAIL ≥ 3 次 → 标记疑似断言漂移 → 进【待回写项】清单」判定
- **失败可见**：报告落盘 `{story_path}/{项目}/{容器链}/{模块}/{模块}-功能-执行报告.md`，可被宿主/用户拉取
- 低置信度测试点（校准模式）只做「校准采集」，不判 FAIL

触发源（DSH schedule / cron / CI / Hook）由宿主环境提供，本 capability 不规定触发器。

## 验证模式 vs 校准模式

执行时分两模式（分流依据：qa-understand/qa-functional-test 的置信度标注，标注是测试点产出契约的必填项）：

- **验证模式**（高置信度测试点 `✓` 等，或无标注时默认）：正常 pass/fail，任一测试点 FAIL → TC FAIL
- **校准模式**（低置信度测试点 `待代码确认`/`⚠️`/新 feature 推理测试点）：首次执行不判 FAIL，产出「校准差异报告」（格式见 story-formats.md），按四分类归因（推理失真/实现漂移/文档不完整/产品口径变更）分流处置

## 缺陷验收模式

验收 = **修复有效性判断**，在围栏内自主执行（围栏权威见 `contracts.json#defects` + `execution.md`「缺陷全生命周期规范·验收」）：

- **新实测**：每次验收必须全新触发（新建浏览器上下文 + 重新登录 + 重新触发操作），禁止复用上文/历史结论；证据必须是「本次新触发」的新记录（新流水号/批次号/明细 id）。
- **新数据证据**：证据记录时间须晚于修复部署时间；聚合/落账/透传类缺陷须主动触发新操作生成新记录。
- **回归 1-hop 基线**：覆盖缺陷所属模块 + 其 `depends_on`/`business_related` 上下游，避免单一修复衍生其他问题。
- **漂移回流**：验收中发现 story 测试点漂移，记入【待回写项】，复用「实测反哺」（见本 SKILL【待回写项】准入标准）。

结论处置（通过→缺陷 issue 流转 `started_3`（待发布）+ 云效终态 / 不通过→缺陷 issue 流转 `todo`（待定）打回 + @开发；状态驱动，见 `execution.md`「缺陷全生命周期规范」+ `multica-method.md`）与评论留证同一步。**通过流转 `started_3` 前，完成「收尾反哺」**（story 优化阻断 gate + 测试模型优化声明 gate，见 `multica-method.md`「收尾反哺」）。围栏内如何触发、结论如何表达由执行上下文自主决定。
