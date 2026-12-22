# 用例执行规范

qa-execution 的执行标准：断言类型定义、MCP 工具映射、执行规则。

> 章节导航：断言类型权威定义（UI 断言 · 视觉样式断言 · Console 断言 · API 断言 · DB 断言）· 断言规则写入格式 · 执行规则 · 访问方法契约 · MCP 工具使用约定 · 断言校准与验证模式 · 执行结果五态 · 缺陷全生命周期规范（提单 · 验收 · 评论）

---

## 断言类型权威定义

以下为所有断言类型的**唯一权威来源**。cases.md 引用此文件，不重复定义。
每条测试点的语义、参数格式和执行代码在此唯一定义。

### UI 断言（由 Playwright MCP 执行）

| 类型 | 格式 | 参数说明 | Playwright 验证代码 |
|------|------|---------|-------------------|
| `element-exists` | `element-exists(selector)` | CSS 选择器，存在即可 | `!!document.querySelector(selector)` |
| `element-not-exists` | `element-not-exists(selector)` | CSS 选择器，不应存在 | `!document.querySelector(selector)` |
| `element-count` | `element-count(selector, n)` | CSS 选择器 + 期望数量 | `document.querySelectorAll(selector).length === n` |
| `element-text` | `element-text(selector, "text")` | CSS 选择器 + 期望文本 | `el.textContent.includes("text")` |
| `element-width` | `element-width(selector, px)` | CSS 选择器 + 像素值 | `el.offsetWidth === px` |
| `element-enabled` | `element-enabled(selector)` | CSS 选择器，元素可用（未 disabled） | `!document.querySelector(selector)?.disabled` |
| `element-disabled` | `element-disabled(selector)` | CSS 选择器，元素禁用（disabled） | `document.querySelector(selector)?.disabled === true` |
| `message-contains` | `message-contains("text")` | 期望文本（不含选择器，固定查 `.el-message__content`）；**仅限 toast 提示** | `.el-message__content` 任一 `.includes("text")` |
| `url-contains` | `url-contains("text")` | 期望 URL 片段 | `page.url().includes("text")` |

> **`@句柄`（元素定位抽象）**：UI/视觉样式断言的首个参数（选择器位置）支持 `@句柄` 语义引用（如 `element-text(@metric-card, "x")`），执行时查 `story/{项目}/locators.json` 解析为真实选择器；也支持直接写 CSS 选择器（向后兼容）。`@句柄` 命名见 schema「标识符命名一览表」。机器契约见 `contracts.json#locators`。

> **`message-contains` 仅限 toast**：它固定查 `.el-message__content`（toast 容器）。字段标签 / Tab 名 / 详情字段 / 卡片文案 / 数值 / 状态文本等**元素文本**必须用 `element-text(selector, "text")`，不得用 `message-contains`。反例：`message-contains("{字段值}")` 验证详情字段是错误用法，正确为 `element-text(.{详情容器}, "{字段值}")`。判定口径：仅当验证的是**操作后的弹出提示（toast）**才用 message-contains；验证页面上持久展示的文本一律 element-text。

**持久文本示例清单（高频误用，必须用 element-text）：** 空态文案（「暂无」「暂无资源」「暂无数据」）、状态标签（「已失效」「已上架」「已下架」）、失效提示（「依赖的外部资源已失效」）、字段值 / Tab 名 / 卡片文案。这些不是 toast，一律 element-text。

### 视觉样式断言（由 Playwright MCP 执行，校验与设计稿一致）

> 样式断言值支持可选 `@档位` 后缀（如 `element-font-size(.title, 14@mobile)`），档位清单见 `contracts.json#assertion_types.environment_qualifier`。验证代码统一 `getComputedStyle` / `getBoundingClientRect`。

| 类型 | 格式 | 参数说明 | Playwright 验证代码 |
|------|------|---------|-------------------|
| `element-color` | `element-color(selector, "rgb(24,144,255)")` | CSS 选择器 + 期望文字颜色 | `getComputedStyle(el).color === "rgb(24, 144, 255)"` |
| `element-background-color` | `element-background-color(selector, "#fff")` | CSS 选择器 + 期望背景色 | `getComputedStyle(el).backgroundColor` |
| `element-font-size` | `element-font-size(selector, 16)` | CSS 选择器 + 期望字号 px | `parseFloat(getComputedStyle(el).fontSize) === 16` |
| `element-font-family` | `element-font-family(selector, "PingFang SC")` | CSS 选择器 + 期望字体族 | `getComputedStyle(el).fontFamily.includes("PingFang SC")` |
| `element-font-weight` | `element-font-weight(selector, "700")` | CSS 选择器 + 期望字重 | `getComputedStyle(el).fontWeight === "700"` |
| `element-padding` | `element-padding(selector, "top", 12)` | CSS 选择器 + 方向(all/top/right/bottom/left) + 期望 px | `parseFloat(getComputedStyle(el).paddingTop) === 12` |
| `element-margin` | `element-margin(selector, "top", 8)` | CSS 选择器 + 方向 + 期望 px | `parseFloat(getComputedStyle(el).marginTop) === 8` |
| `element-size` | `element-size(selector, 380, 640)` | CSS 选择器 + 期望宽 + 期望高 | `el.offsetWidth === 380 && el.offsetHeight === 640` |
| `element-position` | `element-position(selector, 100, 50)` | CSS 选择器 + 期望 x + 期望 y（相对视口） | `getBoundingClientRect(el).x === 100 && .y === 50` |
| `element-border-radius` | `element-border-radius(selector, 8)` | CSS 选择器 + 期望圆角 px | `parseFloat(getComputedStyle(el).borderRadius) === 8` |

### Console 断言（由 Playwright MCP 执行）

| 类型 | 格式 | 参数说明 | Playwright 验证代码 |
|------|------|---------|-------------------|
| `console-error-contains` | `console-error-contains("text")` | 期望文本（console 的 error 级别输出） | `browser_console_messages(level="error")` 任一消息 `.includes("text")` |

### API 断言

> 全部 API 断言由 Playwright MCP 执行（废弃 CDP Network MCP）。被动观察：`browser_network_requests` 列出请求 + `browser_network_request` 读请求/响应体；主动直调：`page.request.get/post`。

| 类型 | 格式 | 参数说明 | 验证逻辑 |
|------|------|---------|---------|
| `api-status` | `api-status(pattern, code)` | URL 正则 + HTTP 状态码 | `browser_network_request` → `response.status === code` |
| `api-field-exists` | `api-field-exists(pattern, "field")` | URL 正则 + JSON 字段名 | `browser_network_request(part="response-body")` → `JSON.parse(body)[field] !== undefined` |
| `api-field-value` | `api-field-value(pattern, "path", val)` | URL 正则 + JSON 字段路径 + 期望值。路径支持嵌套（如 `data.records[0].{字段}`）；顶层字段向后兼容（路径不含 `.`/`[]` 时按顶层取值） | 按路径解析 `JSON.parse(body)`：含 `.`/`[]` 时逐层取值，否则顶层取值；结果 === val |
| `network-contains` | `network-contains(pattern)` | URL 正则，捕获到匹配该 pattern 的网络请求 | `browser_network_requests` 列表含匹配 URL 的请求 |
| `api-request-field-value` | `api-request-field-value(pattern, "field", val)` | URL 正则 + JSON 字段名 + 期望值（请求体） | `browser_network_request(part="request-body")` → `JSON.parse(body)[field] === val` |
| `api-code` | `api-code(pattern, code)` | URL 正则 + 业务码（区分业务成功/业务拦截，二者可能同为 HTTP 200） | `browser_network_request(part="response-body")` → `JSON.parse(body).code === code` |

### DB 断言

> db-field-value / db-row-count 由 psql 执行（只读 SELECT）。需网关注入 `db_psql_available=true`，否则 SKIP。访问方法契约见 `contracts.json#dependencies.access_methods`。「连接」参数 = 库名 ref（`databases[].ref`）**或表名**（`databases[].table_scope` 内的表，反查所属库装载连接信息）；引用闭环与降级见 `contracts.json#dependencies.db_connection_closure`。

| 类型 | 格式 | 参数说明 | 验证逻辑 |
|------|------|---------|---------|
| `db-field-value` | `db-field-value(表, 字段, 期望值)` | 表名（table_scope 内）+ 字段名 + 期望值 | 表存在「字段=期望值」的行 → PASS |
| `db-row-count` | `db-row-count(表, 条件, 期望数)` | 表名（table_scope 内）+ WHERE 条件 + 期望行数 | `SELECT COUNT(*) FROM {表} WHERE {条件}` → 结果 === 期望数 |

---

## 断言规则写入格式（TC 文件中）

每个 `→ 预期：` 后紧跟一个或多个 `→ 断言：`：

```
→ 预期：{人读的自然语言描述}
→ 断言：{类型}({参数})
→ 断言：{类型}({参数})
```

**格式规则：**

| 规则 | 说明 |
|------|------|
| 同步产出 | 断言规则与预期由 qa-functional-test 同步产出，不可后补 |
| 紧跟原则 | `→ 断言：` 行紧接在对应的 `→ 预期：` 行之后 |
| 一对多 | 一个 `→ 预期：` 可对应多个 `→ 断言：` |
| 参数引号 | 参数含空格或特殊字符时用双引号包裹（如 `"提示文案"`） |
| 类型限域 | 断言类型名必须在本文档定义的 28 种范围内 |

**示例：**

```
1. 展开右侧侧边栏         → 预期：条目按"今天""昨天""近7天""近30天""更早"五组展示
   → 断言：element-count(.item-label, 5)
   → 断言：element-text(.item-label, "今天")

2. 输入框为空点击发送     → 预期：弹出黄色警告"提示文案"
   → 断言：message-contains("提示文案")
```

---

## 执行规则

| 规则 | 说明 |
|------|------|
| 优先级顺序 | P0 → P1 → P2 → P3 |
| 前置条件 | 不满足 → SKIP + 记录原因 |
| 测试点缺失 | TC 无任何断言规则 → SKIP（提示通过 qa-functional-test 更新 TC） |
| 失败判定 | 同一条 TC 中任一测试点 FAIL → TC 整体标记 FAIL |
| API 断言失败 | `browser_network_requests` 无匹配 pattern 的请求 → FAIL |
| 批量优化 | 同页面的多条测试点在单次 `browser_evaluate` 中批量执行 |

---

## 访问方法契约

执行依赖（DB/redis/MQ/第三方/文件/时间/配置）的访问方法分两态，权威定义见 `contracts.json#dependencies.access_methods`：

- `read-verify`（默认）：无副作用，无需确认，直接执行。
- `write-mock`（例外）：有副作用，必须满足安全围栏五边界（`contracts.json#dependencies.safety_fence`）且经人类评审确认（`contracts.json#dependencies.permission_shift_left`），否则执行期机器拦截，不新增判断。

DB 断言（`db-field-value` / `db-row-count`）默认只读 SELECT；需要写 mock（如 UPDATE/SET 造数据）时走上述 write-mock 契约，且写前快照可还原。

---

## MCP 工具使用约定

| 场景 | 首选工具 |
|------|---------|
| 导航到页面 | Playwright `browser_navigate` |
| UI 断言执行 | Playwright `browser_evaluate`（单次批量执行多条 UI 断言） |
| 视觉样式断言执行 | Playwright `browser_evaluate`（getComputedStyle / getBoundingClientRect 批量） |
| Console 断言执行 | Playwright `browser_console_messages`（level=error 过滤运行时错误） |
| API 断言执行 | 被动观察用 Playwright `browser_network_requests` / `browser_network_request`；主动直调用 `browser_run_code_unsafe(page => page.request.*)` |
| 联合测试点 | 同一条 TC 中 UI/Console/样式/API 断言全部走 Playwright MCP |

---

## 断言校准与验证模式

左移推理产出的测试点是「假设」不是「事实」。执行时分两模式（分流依据见 qa-understand/qa-functional-test 的置信度标注）：

**验证模式**（高置信度测试点）：正常 pass/fail，任一测试点 FAIL → TC FAIL。

**校准模式**（低置信度测试点：`待代码确认` / `⚠️` / 新 feature 推理测试点）：首次执行不判 FAIL，产出「校准差异报告」。

> **置信度标注是测试点产出契约的必填项**（qa-understand/qa-functional-test 产出测试点时必标）。qa-execution 按标注分流：低置信度 → 校准模式，高置信度（`✓` 等）→ 验证模式。标注缺失属于上游产出缺陷（由 qa-audit 审计告警），qa-execution 对无标注测试点默认按验证模式执行。

四分类归因不变式：

| 归因 | 判据 | 处置 |
|------|------|------|
| 推理失真 | 实测值能被文档另一种解释覆盖 | 自动改测试点（可回写） |
| 实现漂移/文档过时 | 实测值与文档明确矛盾 | 上报，人拍板报 bug 还是改文档 |
| 文档输入不完整 | 文档根本没写该细节 | 回写待确认项 |
| 产品口径变更/方向反转 | 测试点预期方向与实测相反（如「必展示」vs「条件不展示」），非文档缺陷而是产品口径未收敛 | 上报，人确认口径后回写测试点；不判 FAIL |

校准差异报告格式见 story-formats.md「校准差异报告」章节。

## 执行结果五态

执行报告每条 TC 的结果态（执行报告为快照产物，见 handbook「story 维护约定」）：

| 状态 | 定义 | 证据要求 | 是否计入通过率分母 |
|------|------|---------|------------------|
| PASS | 显式实测符合预期 | 实测值 + 预期值 | ✅ 计入 |
| FAIL | 显式实测不符预期 | 实测值 + 预期值 + 缺陷单 | ✅ 计入 |
| SKIP | 客观障碍无法执行 | 具体障碍（支付通道/故障注入/短信等）| ❌ 不计 |
| 本期不做 | 产品确认不覆盖 | 产品确认记录（业务逻辑「本期不做」标记）| ❌ 不计 |
| 逻辑覆盖 | 逐值展开的确定性边界值，代表性取值已验但未逐条执行 | 代表性取值实测证据 | ❌ 不计，单列 |

**通过率 = 显式 PASS / (显式 PASS + 显式 FAIL)**；SKIP / 本期不做 / 逻辑覆盖 不参与分母。

> **「逻辑覆盖」与「PASS」的边界**：「逻辑覆盖」是「逐值展开」的确定性边界值（如名称逐字长度、折扣逐档、份数逐值），代表性取值已实测、但未逐条显式执行。**禁止把逻辑覆盖冒充 PASS**——执行报告汇总行必须单列「逻辑覆盖」数量，不得并入 PASS。

---

## 执行哲学（造数与环境边界）

> 执行测试的判据，非步骤。语义权威见 `contracts.json#dependencies`（安全围栏）与本文件。

### 造数优先 E2E

数据准备的第一通道是 **E2E 真实触发**（发对话 / 下单 / 配置等真实用户行为）。E2E 造数本身即回归前置场景——既造数又扩覆盖、易暴露前置链路问题。**仅当 E2E 无法触发该前置**（特定 MQ 消息 / 历史脏数据 / 异常态 / 无 UI 入口）才求助开发用 DB/MQ 造数（走 write-mock 契约）。

判据：能用 E2E 触发的前置，不用 DB/MQ 造数；只有 E2E 触达不到的前置才兜底 DB/MQ。

### 环境全覆盖（生产可回归）

回归可在 test/staging/**production** 执行，不以「生产排除」为默认。生产回归遵守「生产安全边界」：

- 只读断言优先（DB 断言只读 SELECT、API 只读、UI 只读）
- 造数走真实 E2E 触发（真实用户行为），不直改生产 DB/MQ/配置
- 写操作（write-mock）恒排除——write-mock 白名单仍为 test/staging（见 `contracts.json#dependencies.safety_fence.environment`）

判据：生产 `executable=true` 可回归；生产 write-mock 恒排除。

### 循环至无 skip

SKIP 是待消除的临时态，不是终点。测试模型须自主循环消除 SKIP——换通道（API/UI/E2E）、换造数手段、换环境，直到客观无解才上报阻塞。最终 PASS/FAIL 由测试负责人判定，模型只汇报证据不做终判。

判据：SKIP 不是结果态，是待消除态；模型须循环消除至客观无解，不把 SKIP 当终点。

---

## 缺陷全生命周期规范

测试执行发现缺陷后，提单、验收、评论三环节必须满足以下规范。违反由 qa-audit 审计告警。机器可判定不变式见 `contracts.json#defects`。

### 提单

1. **标题（subject）**：一句话，≤30 字，格式 `[{项目}-{模块}] {缺陷现象}`。禁止把复现/预期/异常/影响等堆进标题。
2. **描述（description）**：结构化 MARKDOWN，内容必含五类信息（权威定义见 `multica-method.md`「缺陷提单」，勿在此复制）。禁止标题堆砌、禁止纯标题无描述。
3. **完整请求 URL**：接口类缺陷必须附上完整请求 URL + HTTP 方法 + 关键请求参数（body/query/鉴权头说明），方便开发直接复现排查。示例：`{方法} https://{host}{路径}` body `{"{字段}": {值}}` → 返回 `code={业务码} {错误信息}`。真实 URL/参数/业务码只出现在 story/{项目}/dependencies.json 的 defects 段，practices 层用占位符。
4. **任务类型标记**：外部缺陷系统若支持任务类型字段（如「缺陷/需求」），提单时必须标记为「缺陷」。

### 验收

**验收真实性铁律**：缺陷验收必须触发新操作、观察新数据，禁止用历史数据判断修复状态。

**「新实测」判据**：每次缺陷验收必须**全新触发**（新建浏览器上下文 + 重新登录 + 重新触发操作），产出「新记录」证据（新流水号 / 新批次号 / 新明细 id）；**禁止把本会话或上文中的历史结论、历史截图、历史测试点当作验收证据**。验收结论必须能追溯到一条「本次新触发」的实测证据链。

> 历史数据因缺陷修复成为脏数据（余额/批次/状态错乱），不可复用。验收证据 = 新触发的操作（发对话/购买/配置）+ 新产生的记录（新流水号 / 新批次号 / 新明细 id）。无新数据证据的验收结论一律判无效。

三条验收围栏（机器可判定不变式见 `contracts.json#defects`）：
- **证据新鲜性**：验收证据的记录时间必须晚于修复部署/提交时间（部署锚点）；证据早于部署锚点 = 历史脏数据，结论判无效。
- **主动造数**：聚合/落账/透传类缺陷须主动触发新操作生成新记录，不得仅被动读列表最新记录（最新记录可能是部署前旧数据）。
- **回归基线**：验收须覆盖缺陷所属模块 + 其 1-hop 上下游（`depends_on`/`business_related`，见 handbook「双螺旋自迭代模型」上下游测试点机制），避免单一修复衍生其他问题。

验收结论处置（状态驱动，对象边界见 `tech-stacks/functional/multica-method.md`）：通过 → 缺陷 issue（Multica 通道二）流转 `started_3`（待发布）+ 外部缺陷系统（云效）流转终态（已完成），**流转前完成「收尾反哺」**（见 `multica-method.md`「收尾反哺」）；不通过 → 缺陷 issue 流转 `todo`（待定，打回开发侧，@开发 agent）。状态变更与评论留证同一步（先留证据，再改状态）。

### 评论

缺陷验收后（通过/不通过），必须在缺陷单评论里留验收结论 + 实测证据（实测值 / 预期值 / 结论），不得只流转状态不留言。
