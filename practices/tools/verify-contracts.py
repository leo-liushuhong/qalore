#!/usr/bin/env python3
"""
qalore 契约一致性校验脚本。

校验三件事：
1. story 数据满足契约（testpoint_seq == max+1、断言类型合法、tc_count 一致）
2. 所有副本（SKILL.md / adapters / practices .md）与 contracts.json 一致
3. 单一权威源（同一语义不出现第二个"定义"）

用法：
    python3 verify-contracts.py

退出码：0 = 全部通过；1 = 存在违反契约的问题。
"""

import json
import os
import re
import sys
import glob

CONFIG_PATH = os.path.expanduser("~/.dsh/qalore-config.json")

# Windows 下 stdout/stderr 默认编码为 GBK，无法输出 ✅/❌ emoji；强制 UTF-8
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def load_paths():
    """从 qalore-config.json 读取 practices_path / story_path（路径约束）。"""
    with open(CONFIG_PATH, encoding="utf-8-sig") as f:
        cfg = json.load(f)
    practices = cfg.get("practices_path")
    story = cfg.get("story_path")
    if not practices or not story:
        print(f"❌ qalore-config.json 缺少 practices_path / story_path：{CONFIG_PATH}")
        sys.exit(1)
    return practices, story


def load_contracts(practices):
    """加载 contracts.json。"""
    p = os.path.join(practices, "contracts.json")
    if not os.path.exists(p):
        print(f"❌ 缺少契约文件：{p}")
        sys.exit(1)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def iter_leaf_modules(modules, path=()):
    """递归遍历 modules，yield (容器链, 叶子模块字典)。

    容器（含 sub_modules）不产出，仅下钻；叶子模块（无 sub_modules）产出。
    容器链为路径组件元组（容器名... + 叶子模块名），叶子模块名 = chain[-1]。
    """
    for name, m in modules.items():
        if isinstance(m, dict) and "sub_modules" in m:
            yield from iter_leaf_modules(m["sub_modules"], path + (name,))
        else:
            yield path + (name,), m


def check_testpoint_seq_data(story):
    """校验 story 数据：testpoint_seq == max(assert ID) + 1（递归遍历叶子模块）。"""
    problems = []
    total = 0
    for jf in glob.glob(os.path.join(story, "**", "index.json"), recursive=True):
        with open(jf, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("kind") == "product_router":
            continue
        base = os.path.dirname(jf)
        rel = os.path.relpath(jf, story)
        for chain, m in iter_leaf_modules(d.get("modules", {})):
            if "testpoint_seq" not in m:
                continue
            total += 1
            mx = 0
            mdir = os.path.join(base, *chain)
            for mf in glob.glob(os.path.join(mdir, "*-功能-*.md")):
                with open(mf, encoding="utf-8") as f:
                    ids = re.findall(r"\[testpoint-[A-Z]+-(\d+)\]", f.read())
                if ids:
                    mx = max(mx, max(int(x) for x in ids))
            expect = mx + 1
            if m["testpoint_seq"] != expect:
                problems.append(f"[testpoint_seq 数据] {rel}/{'/'.join(chain)}: testpoint_seq={m['testpoint_seq']}, 应为 {expect}")
    return total, problems


def check_assertion_types(story, contracts):
    """校验 story 里实际使用的断言类型都在 contracts 定义范围内。"""
    problems = []
    defined = set(contracts["assertion_types"]["types"])
    # count 与 types 实际数量必须一致（防止加类型忘 bump count）
    declared_count = contracts["assertion_types"].get("count")
    if declared_count is not None and declared_count != len(defined):
        problems.append(f"[断言类型] contracts count={declared_count} != types 实际 {len(defined)}")
    used = set()
    for f in glob.glob(os.path.join(story, "**", "*.md"), recursive=True):
        with open(f, encoding="utf-8") as fh:
            txt = fh.read()
        for m in re.findall(r"→ 断言：([a-z-]+)\(", txt):
            used.add(m)
    undefined = used - defined
    if undefined:
        problems.append(f"[断言类型] story 使用了未定义类型：{sorted(undefined)}")
    return len(used), problems


def check_testpoint_seq_copies(practices, skill, contracts):
    """校验 testpoint_seq 语义副本：所有出现点语义应与 contracts 一致（max+1）。"""
    problems = []
    skill_dir = skill if skill else ""
    roots = [practices]
    if skill_dir:
        roots.append(skill_dir)

    # 旧语义特征（"最大序号"且无 +1）——需要人工语义判断，脚本只做启发式提示
    for root in roots:
        for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True):
            # 跳过 changelog 历史数据
            if "changelog" in f.lower():
                continue
            with open(f, encoding="utf-8") as fh:
                lines = fh.readlines()
            for i, line in enumerate(lines):
                # 检测"初始为 0"（旧语义：最大序号从 0 起）
                if "testpoint_seq" in line and "初始为 0" in line:
                    problems.append(f"[testpoint_seq 副本] {os.path.relpath(f, '/')}:{i+1} 仍是旧语义（初始为 0，应为初始 1）")
                # 检测"当前最大序号"（旧语义）
                if "testpoint_seq" in line and "当前最大序号" in line and "已分配的最大" not in line:
                    pass  # 留给人审，启发式不强
    return problems


def check_assertion_type_copies(practices, skill, contracts):
    """校验断言类型计数的副本一致性。"""
    problems = []
    expected_count = contracts["assertion_types"]["count"]
    skill_dir = skill if skill else ""

    # 检查 cases.md / execution.md / handbook.md / qa-execution / qa-functional-test 里的"N 种"引用
    targets = [
        os.path.join(practices, "tech-stacks", "functional", "cases.md"),
        os.path.join(practices, "tech-stacks", "functional", "execution.md"),
        os.path.join(practices, "common", "handbook.md"),
        os.path.join(skill_dir, "capability", "qa-execution", "SKILL.md"),
        os.path.join(skill_dir, "capability", "qa-functional-test", "SKILL.md"),
    ]
    for f in targets:
        if not os.path.exists(f):
            continue
        with open(f, encoding="utf-8") as fh:
            txt = fh.read()
        # 找"定义的 N 种范围内"或"N 种测试点"等
        counts = re.findall(r"(\d+)\s*种(?:范围|测试点)", txt)
        for c in counts:
            if int(c) != expected_count:
                problems.append(f"[断言类型计数] {os.path.relpath(f, '/')} 声明 {c} 种，应为 {expected_count} 种")
    return problems


def check_counting_formulas(story):
    """校验计数字段：tc_count / pending_count 与源数据一致（审计步骤4 C，递归遍历叶子模块）。"""
    problems = []
    total = 0
    total_testpoint_sum = 0
    total_tc_sum = 0
    for jf in glob.glob(os.path.join(story, "**", "index.json"), recursive=True):
        with open(jf, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("kind") == "product_router":
            continue
        base = os.path.dirname(jf)
        rel = os.path.relpath(jf, story)
        for chain, m in iter_leaf_modules(d.get("modules", {})):
            st = m.get("status", {})
            mname = chain[-1]
            mdir = os.path.join(base, *chain)

            # tc_count ← TC 文件「用例 ID：」行数
            if "tc_count" in st:
                total += 1
                tcfile = os.path.join(mdir, f"{mname}-功能-测试用例.md")
                actual = 0
                if os.path.exists(tcfile):
                    with open(tcfile, encoding="utf-8") as fh:
                        actual = sum(1 for ln in fh if ln.startswith("用例 ID："))
                if actual != st["tc_count"]:
                    problems.append(
                        f"[tc_count] {rel}/{'/'.join(chain)}: 声明 {st['tc_count']}, 实际 {actual}"
                    )

            # pending_count ← BL + CL + DL 中 [pending] 行数
            if "pending_count" in st:
                pend = 0
                for kind in ("业务逻辑", "代码逻辑", "设计逻辑"):
                    p = os.path.join(mdir, f"{mname}-功能-{kind}.md")
                    if os.path.exists(p):
                        with open(p, encoding="utf-8") as fh:
                            pend += sum(1 for ln in fh if "[pending]" in ln)
                if pend != st["pending_count"]:
                    problems.append(
                        f"[pending_count] {rel}/{'/'.join(chain)}: 声明 {st['pending_count']}, 实际 {pend}"
                    )

            # BL/CL/DL 头「测试点：N 条」← 文件实际 [testpoint- 行数（contracts counting_formulas.bl/cl/dl_header_testpoints）
            for kind in ("业务逻辑", "代码逻辑", "设计逻辑"):
                p = os.path.join(mdir, f"{mname}-功能-{kind}.md")
                if os.path.exists(p):
                    with open(p, encoding="utf-8") as fh:
                        lines = fh.readlines()
                    actual_assert = sum(1 for ln in lines if "[testpoint-" in ln)
                    total_testpoint_sum += actual_assert
                    header_decl = None
                    for ln in lines[:3]:
                        m2 = re.search(r"测试点：(\d+) 条", ln)
                        if m2:
                            header_decl = int(m2.group(1))
                            break
                    if header_decl is not None and header_decl != actual_assert:
                        problems.append(
                            f"[header_testpoints] {rel}/{'/'.join(chain)}/{kind}: 头部声明 {header_decl}, 实际 {actual_assert}"
                        )

            # TC 头「用例总数：N 条」← 文件实际「用例 ID：」行数（contracts counting_formulas.tc_header_total）
            tcfile = os.path.join(mdir, f"{mname}-功能-测试用例.md")
            if os.path.exists(tcfile):
                with open(tcfile, encoding="utf-8") as fh:
                    lines = fh.readlines()
                actual_tc = sum(1 for ln in lines if ln.startswith("用例 ID："))
                total_tc_sum += actual_tc
                header_decl = None
                for ln in lines[:3]:
                    m2 = re.search(r"用例总数：(\d+) 条", ln)
                    if m2:
                        header_decl = int(m2.group(1))
                        break
                if header_decl is not None and header_decl != actual_tc:
                    problems.append(
                        f"[header_tc_total] {rel}/{'/'.join(chain)}/{mname}: 头部声明 {header_decl}, 实际 {actual_tc}"
                    )
    # 测试点-用例闭环（全局）：总用例数 ≥ 总测试点数（用例沿变量维度拓扑展开，一测试点可对应多用例；跨模块归属不影响全局总量）
    if total_tc_sum < total_testpoint_sum:
        problems.append(
            f"[testpoint_tc_closure] 全局总用例数 {total_tc_sum} < 总测试点数 {total_testpoint_sum}，测试点更新后用例未同步（强制闭环）"
        )
    return total, problems


def check_id_rules(story, contracts):
    """校验 ID 规则：tc_prefix / mm_short_id 格式 + TC ID 格式与唯一性（审计步骤4/5，递归遍历叶子模块）。"""
    problems = []
    id_rules = contracts["id_rules"]
    for jf in glob.glob(os.path.join(story, "**", "index.json"), recursive=True):
        with open(jf, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("kind") == "product_router":
            continue
        base = os.path.dirname(jf)
        rel = os.path.relpath(jf, story)
        for chain, m in iter_leaf_modules(d.get("modules", {})):
            mname = chain[-1]
            tp = m.get("tc_prefix")
            if tp is not None and not re.fullmatch(r"[A-Z]{2,5}", tp):
                problems.append(f"[tc_prefix] {rel}/{'/'.join(chain)}: '{tp}' 不符合 {id_rules['tc_prefix']}")

            msid = m.get("mm_short_id")
            if msid is not None:
                if not re.fullmatch(r"[a-z]{2,5}", msid):
                    problems.append(f"[mm_short_id] {rel}/{'/'.join(chain)}: '{msid}' 不符合 {id_rules['mm_short_id']}")
                elif tp and msid != tp.lower():
                    problems.append(f"[mm_short_id] {rel}/{'/'.join(chain)}: '{msid}' != tc_prefix 小写 '{tp.lower()}'")

            tcfile = os.path.join(base, *chain, f"{mname}-功能-测试用例.md")
            if os.path.exists(tcfile):
                with open(tcfile, encoding="utf-8") as fh:
                    seqs = []
                    for ln in fh:
                        if ln.startswith("用例 ID："):
                            tid = ln.strip().split("：", 1)[1].strip()
                            mtc = re.fullmatch(r"TC-([A-Z]{2,5})-(\d+)", tid)
                            if not mtc:
                                problems.append(f"[tc_id_format] {rel}/{'/'.join(chain)}: '{tid}' 不符合 TC-{{PREFIX}}-{{seq}}")
                            else:
                                if tp and mtc.group(1) != tp:
                                    problems.append(f"[tc_id_format] {rel}/{'/'.join(chain)}: '{tid}' 前缀 {mtc.group(1)} != tc_prefix {tp}")
                                seqs.append(int(mtc.group(2)))
                    if len(seqs) != len(set(seqs)):
                        problems.append(f"[tc_id_continuity] {rel}/{'/'.join(chain)}: 存在重复用例序号")
    return problems


def check_index_version_consistency(practices, story):
    """校验 index.json version == changelog[0].version（审计步骤1 F 第2项）。"""
    problems = []
    idx = os.path.join(practices, "index.json")
    with open(idx, encoding="utf-8") as f:
        p = json.load(f)
    if p.get("version") and p.get("changelog"):
        if p["version"] != p["changelog"][0]["version"]:
            problems.append(
                f"[version] practices/index.json: version={p['version']} != changelog[0]={p['changelog'][0]['version']}"
            )
    for jf in glob.glob(os.path.join(story, "**", "index.json"), recursive=True):
        with open(jf, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("kind") == "product_router":
            continue
        if "version" in d or "changelog" in d:
            first = (d.get("changelog") or [{}])[0].get("version")
            if d.get("version") != first:
                problems.append(f"[version] {os.path.relpath(jf, story)}: version 与 changelog[0] 不一致")
    return problems


def check_dependencies(story, contracts):
    """校验依赖登记：生产 write-mock 排除 + 秘密脱敏 + 写 mock 确认标记（审计步骤：依赖一致性）。"""
    problems = []
    total = 0
    dep_files = glob.glob(os.path.join(story, "**", "dependencies.json"), recursive=True)
    for df in dep_files:
        total += 1
        rel = os.path.relpath(df, story)
        try:
            with open(df, encoding="utf-8") as f:
                d = json.load(f)
        except Exception as e:
            problems.append(f"[dependencies] {rel}: JSON 解析失败：{e}")
            continue
        # 环境校验：executable == true ⟹ web_url 非空（生产可回归，不再阻断 prod executable；prod write-mock 排除见 safety_fence.environment 语义围栏）
        for env in d.get("environments", []):
            if env.get("executable") is True and not env.get("web_url"):
                problems.append(f"[dependencies] {rel}: 环境 '{env.get('id', '?')}' executable 为 true 但 web_url 为空，违反 executable_env")
        # 凭证解析格式：credential_ref 必须 secret: 前缀且非空
        for env in d.get("environments", []):
            for acc in env.get("accounts", []):
                cref = acc.get("credential_ref", "")
                if cref and (not cref.startswith("secret:") or cref.strip() == "secret:"):
                    problems.append(f"[dependencies] {rel}: 账号 '{acc.get('label', '?')}' credential_ref 格式非法（须 secret:{{项目}}/{{账号名}}）：{cref[:20]}")
        # 秘密脱敏：键名含 password/token/secret/credential/passwd 且值为明文 → 泄漏
        # 扩展：值模式匹配——自由文本字段（note 等）中的「密码/口令 + 明文」也告警
        _pwd_value_re = re.compile(r'(密码|口令|password|passwd)\s*[:：=]?\s*[0-9A-Za-z]{4,}')
        def scan_secrets(obj, path=""):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    scan_secrets(v, f"{path}.{k}" if path else k)
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    scan_secrets(v, f"{path}[{i}]")
            elif isinstance(obj, str):
                key = path.split(".")[-1].split("[")[0].lower()
                # 排除过期时间字段（expires/expiry 是时间戳/日期，非秘密；避免 token_expires_at 等被误报为明文秘密）
                if "expires" in key or "expiry" in key:
                    return
                if any(s in key for s in ("password", "token", "secret", "credential", "passwd")):
                    if obj and not obj.startswith("secret:") and "{{" not in obj:
                        problems.append(f"[dependencies] {rel}: {path} 疑似明文秘密：{obj[:20]}...")
                if _pwd_value_re.search(obj):
                    problems.append(f"[dependencies] {rel}: {path} 自由文本疑似明文密码：{obj[:60]}")
        scan_secrets(d)
        # 写 mock 确认标记（权限左移：未确认的写 mock 非法）
        for wm in d.get("write_mocks", []):
            if not wm.get("confirmed_by") or not wm.get("confirmed_date"):
                problems.append(f"[dependencies] {rel}: 写 mock '{wm.get('id', '?')}' 缺确认标记（confirmed_by/confirmed_date）")
        # 生产排除：write_mocks[].environment 不得指向生产环境（safety_fence.environment：write-mock 恒排除 prod）
        prod_env_ids = {e.get("id", "") for e in d.get("environments", []) if re.search(r"prod|production|online|release|正式|生产", str(e.get("id", "")), re.I)}
        for wm in d.get("write_mocks", []):
            env = wm.get("environment")
            if not env:
                problems.append(f"[dependencies] {rel}: 写 mock '{wm.get('id', '?')}' 缺 environment 字段（无法校验 prod 排除，违反 safety_fence.environment）")
            elif env in prod_env_ids:
                problems.append(f"[dependencies] {rel}: 写 mock '{wm.get('id', '?')}' 目标环境 '{env}' 为生产环境，违反 safety_fence.environment（write-mock 恒排除 prod）")
        # DB 连接闭环：TC 文件 db 测试点的「连接」参数必须存在于 databases[].ref 或 databases[].table_scope（表名反查库）
        refs = set()
        for env in d.get("environments", []):
            for db in env.get("databases", []):
                if db.get("ref"):
                    refs.add(db["ref"])
                for t in db.get("table_scope", []):
                    refs.add(t)
        base = os.path.dirname(df)
        for tc in glob.glob(os.path.join(base, "**", "*-功能-测试用例.md"), recursive=True):
            with open(tc, encoding="utf-8") as f:
                txt = f.read()
            for m in re.findall(r"db-(?:field-value|row-count)\(([^,)]+)", txt):
                conn = m.strip().strip('"').strip("'")
                if conn and conn not in refs:
                    problems.append(f"[dependencies] {rel}: DB 断言引用连接 '{conn}' 不在 databases[].ref 或 table_scope 中，违反 db_connection_closure")
    return total, problems


def check_external_tools(contracts):
    """校验 external_tools：probe 必填（硬校验）；cli 类工具跨平台探测（软报告，不阻断）。"""
    import shutil
    problems = []
    tools = contracts.get("external_tools", {}).get("tools", {})
    for name, t in tools.items():
        probe = t.get("probe")
        if not probe:
            problems.append(f"[external_tools] {name} 缺 probe 字段（违反 probe_required）")
            continue
        if t.get("type") == "cli":
            if name == "python3":
                ok = True  # verify 本身由 python 解释器运行，python 必然可用
            else:
                ok = shutil.which(probe) is not None
            print(f"    · {name}: {probe} → {'✅ 可用' if ok else '❌ 不可用（首次使用需安装）'}")
    return len(tools), problems


def check_environment_qualifier(story):
    """校验 '@档位' 后缀：story 测试点使用的档位须在 dependencies.json 的 device_profiles 内声明。"""
    problems = []
    declared = set()
    for df in glob.glob(os.path.join(story, "**", "dependencies.json"), recursive=True):
        with open(df, encoding="utf-8") as f:
            d = json.load(f)
        for env in d.get("environments", []):
            for p in env.get("device_profiles", []):
                if isinstance(p, dict) and p.get("id"):
                    declared.add(p["id"])
    if not declared:
        return 0, problems
    used = set()
    for f in glob.glob(os.path.join(story, "**", "*.md"), recursive=True):
        with open(f, encoding="utf-8") as fh:
            txt = fh.read()
        for m in re.findall(r"→ 断言：.*?[0-9]+@([a-zA-Z0-9_-]+)", txt):
            used.add(m)
    undefined = used - declared
    if undefined:
        problems.append(f"[@档位] story 使用了未声明的档位：{sorted(undefined)}（应在 dependencies.json device_profiles 声明）")
    return len(used), problems


def check_audit_alignment(practices):
    """校验 audit 依赖图对齐版本 == practices index.json version（双螺旋版本锚点）。

    qalore practices 每次 version 升级后，audit 的 dependency-map.md 头部「对齐版本」
    必须同步更新，否则 audit 依赖图落后于 qalore，下次审查会漏检 gap 版本新增的 feature。
    本检查让这个 gap 由机器自动暴露，而非靠人工审查发现。
    """
    problems = []
    with open(CONFIG_PATH, encoding="utf-8-sig") as f:
        cfg = json.load(f)
    audit_path = cfg.get("audit_path")
    if not audit_path:
        problems.append("[audit] qalore-config.json 缺少 audit_path，无法校验依赖图对齐版本")
        return 0, problems
    dm = os.path.join(audit_path, "qalore-audit", "dependency-map.md")
    if not os.path.exists(dm):
        problems.append(f"[audit] 依赖图不存在：{dm}")
        return 0, problems
    with open(os.path.join(practices, "index.json"), encoding="utf-8") as f:
        p = json.load(f)
    pv = p.get("version")
    with open(dm, encoding="utf-8") as f:
        content = f.read()
    m = re.search(r"对齐版本\*\*[：:]\s*`([0-9]{4}-[0-9]{2}-[0-9]{2}-v[0-9]+)`", content)
    if not m:
        problems.append(f"[audit] 依赖图头部缺少「对齐版本」声明：{dm}")
        return 0, problems
    av = m.group(1)
    if pv != av:
        problems.append(f"[audit] 依赖图对齐版本 {av} ≠ practices version {pv}（gap：qalore 已更新，audit 依赖图未同步）")
    # audit 版本（自声明演进版本）也必须存在且格式正确，防止被误删或改坏
    m2 = re.search(r"audit 版本\*\*[：:]\s*`([0-9]{4}-[0-9]{2}-[0-9]{2}-v[0-9]+)`", content)
    if not m2:
        problems.append(f"[audit] 依赖图头部缺少「audit 版本」声明：{dm}")
    # 引用闭合（去内容化后，依赖图只引用章节名不复制内容；改名→引用悬空→此处捕获，替代单一 started_3 内容锚点）
    mm = os.path.join(practices, "tech-stacks", "functional", "multica-method.md")
    if os.path.exists(mm):
        with open(mm, encoding="utf-8") as f:
            mm_content = f.read()
        headings = set()
        for h in re.findall(r"^##\s+(.+?)\s*$", mm_content, re.M):
            headings.add(h.split("（")[0].split("(")[0].strip())
        msec = re.search(r"### `practices/tech-stacks/functional/multica-method\.md`.*?(?=\n### |\Z)", content, re.S)
        if msec:
            for line in msec.group(0).splitlines():
                if line.strip().startswith("- `capability/"):
                    for ref in re.findall(r"「([^」]+)」", line):
                        if ref not in headings:
                            problems.append(f"[audit] 依赖图引用 multica 章节「{ref}」不存在（引用悬空/改名残留）：{dm}")
    return 1, problems


def check_module_group_structure(story):
    """校验 module_group 结构不变式（contracts.json#module_group）：kind↔sub_modules↔tc_prefix 互斥一致。"""
    problems = []
    total = 0
    for jf in glob.glob(os.path.join(story, "**", "index.json"), recursive=True):
        with open(jf, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("kind") == "product_router":
            continue
        rel = os.path.relpath(jf, story)

        def walk(modules, path=()):
            nonlocal total
            for name, m in modules.items():
                chain = "/".join(path + (name,))
                if "sub_modules" in m:
                    total += 1
                    if m.get("kind") != "module_group":
                        problems.append(f"[module_group] {rel}/{chain}: 有 sub_modules 但 kind != 'module_group'")
                    for forbidden in ("tc_prefix", "mm_short_id", "testpoint_seq", "status"):
                        if forbidden in m:
                            problems.append(f"[module_group] {rel}/{chain}: 容器不得含 {forbidden}")
                    walk(m["sub_modules"], path + (name,))
                else:
                    if m.get("kind") == "module_group":
                        problems.append(f"[module_group] {rel}/{chain}: kind='module_group' 但无 sub_modules")

        walk(d.get("modules", {}))
    return total, problems


def check_assertion_semantics(story):
    """断言语义检查（审计方案5）：message-contains 误用分层（强字段短语=阻断 / 弱关键词=提示）+ api-field-value 嵌套语法。

    message-contains 是「toast 专用」（固定查 `.el-message__content`），字段标签/详情/Tab/数值/状态文本
    应用 element-text（语义权威见 execution.md）。强字段短语（明确的数据字段名词，几乎不可能是 toast）命中即阻断；
    弱关键词（单字/歧义词）命中仅提示，供人工复核。
    """
    problems = []
    warnings = []
    strong_field = ["使用状态", "使用次数", "调用次数", "视频来源", "素材使用详情", "切片状态", "修改来源", "共享使用次数"]
    weak_field = ["字段", "标签", "详情", "次数", "来源", "版本", "状态", "Tab", "tab"]
    for f in glob.glob(os.path.join(story, "**", "*.md"), recursive=True):
        rel = os.path.relpath(f, story)
        with open(f, encoding="utf-8") as fh:
            txt = fh.read()
        for m in re.finditer(r"message-contains\(\s*[\"']([^\"']+)[\"']\s*\)", txt):
            arg = m.group(1)
            if any(k in arg for k in strong_field):
                problems.append(f"[断言语义] {rel}: message-contains(\"{arg}\") 字段标签误用（应用 element-text）")
            elif any(k in arg for k in weak_field):
                warnings.append(f"[断言语义] {rel}: message-contains(\"{arg}\") 疑似字段标签误用（应用 element-text）")
        for m in re.finditer(r"api-field-value\([^,]+,\s*[\"']([^\"']+)[\"']", txt):
            path = m.group(1)
            if ("[" in path or "]" in path) and path.count("[") != path.count("]"):
                warnings.append(f"[断言语义] {rel}: api-field-value 嵌套路径括号不配对：\"{path}\"")
    return len(problems) + len(warnings), problems, warnings


def check_data_fixtures_defects(story, contracts):
    """校验依赖登记扩展：data_fixtures（factory_id 引用/枚举/fingerprint）+ defects（必填字段）。

    机器可判定不变式见 contracts.json#data_fixtures 与 contracts.json#defects。
    """
    problems = []
    total = 0
    valid_states = {"active", "stale", "cleaned"}
    valid_accept = {"pending", "accepted", "rejected"}
    valid_channels = {"api", "ui", "db"}
    tc_ids = set()
    for tcfile in glob.glob(os.path.join(story, "**", "*-功能-测试用例.md"), recursive=True):
        try:
            with open(tcfile, encoding="utf-8") as f:
                for line in f:
                    if line.startswith("用例 ID："):
                        tc_ids.add(line.strip().split("：", 1)[-1].strip())
        except Exception:
            continue
    for df in glob.glob(os.path.join(story, "**", "dependencies.json"), recursive=True):
        rel = os.path.relpath(df, story)
        try:
            with open(df, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        fixtures = d.get("data_fixtures", {})
        if not isinstance(fixtures, dict):
            problems.append(f"[data_fixtures] {rel}: data_fixtures 应为对象")
            continue
        if not fixtures:
            continue
        total += 1
        factories = fixtures.get("factories", [])
        factory_ids = {x.get("id") for x in factories if isinstance(x, dict) and x.get("id")}
        for fc in factories:
            if isinstance(fc, dict) and fc.get("channel") and fc["channel"] not in valid_channels:
                problems.append(f"[data_fixtures] {rel}: factory '{fc.get('id')}' channel 非法：{fc['channel']}")
        for inst in fixtures.get("instances", []):
            if not isinstance(inst, dict):
                continue
            iid = inst.get("id", "?")
            fid = inst.get("factory_id")
            if fid and fid not in factory_ids:
                problems.append(f"[data_fixtures] {rel}: instance '{iid}' 的 factory_id '{fid}' 不存在")
            if inst.get("state") and inst["state"] not in valid_states:
                problems.append(f"[data_fixtures] {rel}: instance '{iid}' state 非法：{inst['state']}")
            if inst.get("acceptance_status") and inst["acceptance_status"] not in valid_accept:
                problems.append(f"[data_fixtures] {rel}: instance '{iid}' acceptance_status 非法：{inst['acceptance_status']}")
            fp = inst.get("fingerprint")
            if not (isinstance(fp, dict) and fp):
                problems.append(f"[data_fixtures] {rel}: instance '{iid}' fingerprint 缺失或为空")
        for defect in d.get("defects", []):
            if not isinstance(defect, dict):
                continue
            for req in ("bug_id", "source", "status"):
                if not defect.get(req):
                    problems.append(f"[defects] {rel}: 缺陷缺必填字段 {req}")
            st = defect.get("status")
            status_enum = contracts.get("defects", {}).get("invariants", {}).get("status_enum")
            if st and status_enum and st not in status_enum:
                problems.append(f"[defects] {rel}: 缺陷 status 非法：{st}")
            rtc = defect.get("related_tc")
            if rtc is not None:
                if not isinstance(rtc, list) or not all(isinstance(x, str) for x in rtc):
                    problems.append(f"[defects] {rel}: 缺陷 related_tc 应为 TC ID 字符串列表")
                else:
                    for tc in rtc:
                        if tc not in tc_ids:
                            problems.append(f"[defects] {rel}: related_tc 引用了不存在的用例 {tc}")
        if d.get("defects") and not d.get("defects_scope_created_after"):
            problems.append(f"[defects] {rel}: 有 defects 但缺顶层字段 defects_scope_created_after（缺陷统计时间下界，qa-report 产出前阻断）")
    return total, problems


def check_reverse_schema(story):
    """反向 schema 校验（审计方案4）：dependencies.json 顶层字段必须在已知集合内（幽灵字段检测）。"""
    problems = []
    KNOWN_TOP = {
        "environments", "inputs", "unverifiable", "write_mocks",
        "pending_impl", "out_of_scope", "data_fixtures", "defects",
        "defects_scope_created_after", "note"
    }
    total = 0
    for df in glob.glob(os.path.join(story, "**", "dependencies.json"), recursive=True):
        total += 1
        rel = os.path.relpath(df, story)
        try:
            with open(df, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        for k in d.keys():
            if k not in KNOWN_TOP:
                problems.append(f"[反向schema] {rel}: 顶层字段 '{k}' 未在 schema 定义（幽灵字段）")
    return total, problems


def check_locators(story):
    """定位表双向闭环（审计方案1）：测试点 @句柄 ↔ locators.json。"""
    problems = []
    defined = {}
    for lf in glob.glob(os.path.join(story, "**", "locators.json"), recursive=True):
        rel = os.path.relpath(lf, story)
        try:
            with open(lf, encoding="utf-8") as f:
                d = json.load(f)
        except Exception as e:
            problems.append(f"[locators] {rel}: JSON 解析失败：{e}")
            continue
        for h in d.get("locators", {}).keys():
            defined[h] = rel
    used = set()
    for f in glob.glob(os.path.join(story, "**", "*.md"), recursive=True):
        with open(f, encoding="utf-8") as fh:
            txt = fh.read()
        for m in re.findall(r"element-[a-z-]+\(\s*@([a-z][a-z0-9-]*)", txt):
            used.add("@" + m)
    for u in used:
        if u not in defined:
            problems.append(f"[locators] 测试点引用 {u} 但 locators.json 无定义")
    for h in defined:
        if h not in used:
            problems.append(f"[locators] locators.json 定义 {h} 但无测试点引用（死定位）")
    return len(defined), problems


def check_capability_verification(story, practices):
    """能力验证状态统计（审计方案2，报告非阻断）：从 story 数据统计并写 capability-verification.json。"""
    fixtures = 0
    instances = 0
    code_logic_modules = 0
    for jf in glob.glob(os.path.join(story, "**", "index.json"), recursive=True):
        with open(jf, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("kind") == "product_router":
            continue
        for _chain, m in iter_leaf_modules(d.get("modules", {})):
            if m.get("status", {}).get("code_logic"):
                code_logic_modules += 1
    for df in glob.glob(os.path.join(story, "**", "dependencies.json"), recursive=True):
        with open(df, encoding="utf-8") as f:
            d = json.load(f)
        fx = d.get("data_fixtures", {})
        if isinstance(fx, dict):
            fixtures += len(fx.get("factories", []))
            instances += len(fx.get("instances", []))
    print(f"    · data_fixtures: factories={fixtures}, instances={instances}")
    print(f"    · code_logic 模块: {code_logic_modules}")
    return fixtures + instances + code_logic_modules, []


def check_dependency_map_completeness(practices):
    """依赖图完整性（审计方案3 轻量版）：声明 practices_min_version 的 capability 必须在依赖图有记录。"""
    problems = []
    with open(CONFIG_PATH, encoding="utf-8-sig") as f:
        cfg = json.load(f)
    audit_path = cfg.get("audit_path")
    if not audit_path:
        problems.append("[依赖图] qalore-config.json 缺少 audit_path")
        return 0, problems
    dm = os.path.join(audit_path, "qalore-audit", "dependency-map.md")
    if not os.path.exists(dm):
        problems.append(f"[依赖图] 依赖图不存在：{dm}")
        return 0, problems
    with open(dm, encoding="utf-8") as f:
        content = f.read()
    skill_dir = os.path.expanduser("~/.dsh/skills/qalore")
    total = 0
    for sk in glob.glob(os.path.join(skill_dir, "capability", "**", "SKILL.md"), recursive=True):
        with open(sk, encoding="utf-8") as f:
            txt = f.read()
        m = re.search(r"name:\s*(\S+)", txt)
        mm = re.search(r"practices_min_version:\s*[\"']?([^\"'\n]+)", txt)
        if not m or not mm:
            continue
        name = m.group(1)
        if name == "qa-token-report":
            continue  # 已废弃，不参与
        total += 1
        rel = os.path.relpath(sk, skill_dir).replace("\\", "/")
        if name not in content:
            problems.append(f"[依赖图] {name}（{rel}）声明 practices_min_version 但依赖图无记录")
    return total, problems


def check_enterprise_markers(practices, contracts):
    """第 20 项：企业级内容未误入公共级（脱敏）。

    判据：practices 下企业目录（index.json kind=enterprise）的目录名不得出现在公共级文件
    （排除企业目录 + practices/index.json 自身，后者 changelog 是历史数据豁免）。
    """
    problems = []
    enterprise_dirs = set()
    for d in os.listdir(practices):
        p = os.path.join(practices, d)
        if os.path.isdir(p):
            idx = os.path.join(p, "index.json")
            if os.path.exists(idx):
                try:
                    with open(idx, encoding="utf-8") as f:
                        j = json.load(f)
                    if j.get("kind") == "enterprise":
                        enterprise_dirs.add(d)
                except Exception:
                    pass
    if not enterprise_dirs:
        return 0, problems
    for root, dirs, files in os.walk(practices):
        dirs[:] = [d for d in dirs if d not in enterprise_dirs]
        for f in files:
            if not (f.endswith(".md") or f.endswith(".json")):
                continue
            if f == "index.json" and os.path.abspath(root) == os.path.abspath(practices):
                continue
            fp = os.path.join(root, f)
            try:
                with open(fp, encoding="utf-8") as fh:
                    content = fh.read()
            except Exception:
                continue
            for ent in enterprise_dirs:
                if ent in content:
                    problems.append(f"[enterprise] 公共级文件含企业名「{ent}」：{fp}")
    return len(enterprise_dirs), problems


def check_module_granularity(story):
    """模块粒度阈值（第 21 项）：testpoint_seq/tc_count>400 强提示「须拆分」、>200 强提示、空壳模块强提示。拆分是结构变更须用户确认，verify 仅提示不阻断。语义见 contracts.json#module_granularity / module_integrity。"""
    warns = []
    # 空壳 + pending_impl/out_of_scope 登记 = 合法（全局读取所有 dependencies.json 的登记模块集合）
    registered = set()
    for depf in glob.glob(os.path.join(story, "**", "dependencies.json"), recursive=True):
        try:
            with open(depf, encoding="utf-8") as f:
                dd = json.load(f)
            for item in dd.get("pending_impl", []) + dd.get("out_of_scope", []):
                if isinstance(item, dict) and item.get("module"):
                    registered.add(item["module"])
        except Exception:
            pass
    for jf in glob.glob(os.path.join(story, "**", "index.json"), recursive=True):
        with open(jf, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("kind") == "product_router":
            continue
        rel = os.path.relpath(jf, story)
        for chain, m in iter_leaf_modules(d.get("modules", {})):
            st = m.get("status", {})
            aseq = m.get("testpoint_seq", 0)
            tcc = st.get("tc_count", 0)
            bl = st.get("business_logic", False)
            name = "/".join(chain)
            leaf = chain[-1] if chain else name
            if aseq > 400 or tcc > 400:
                warns.append(f"[粒度] {rel}/{name}: testpoint_seq={aseq}/tc_count={tcc} 超过阈值 400（须拆分，结构变更待用户确认）")
            elif aseq > 200 or tcc > 200:
                warns.append(f"[粒度] {rel}/{name}: testpoint_seq={aseq}/tc_count={tcc} 疑似粒度过粗（建议拆分）")
            if tcc == 0 and bl and leaf not in registered:
                warns.append(f"[粒度] {rel}/{name}: tc_count=0 且 business_logic=true（空壳模块，BL 无 TC 覆盖）")
    return len(warns), warns


def check_tc_quality(story):
    """用例质量校验（机器可判定）：①测试维度合法值（提示）②message-contains 误用（提示）③预期后紧跟测试点（提示）④优先级合法值（阻断）。

    合法维度 = 标准 4 种 + 扩展 2 种「状态」「权限」（cases.md 测试维度章节）；但测试维度是 AI 自由扩展字段，
    不同项目有不同约定（如「交互反馈」「正向（通道）」等），非标准维度仅提示供人工复核，不阻断。
    message-contains 持久文本清单来自 execution.md message-contains 章节。
    """
    problems = []
    warns = []
    valid_dims = {"正向", "边界", "异常", "上下游", "状态", "权限"}
    valid_prio = {"P0", "P1", "P2", "P3"}
    persistent_texts = ["暂无", "已失效", "已上架", "已下架", "依赖的外部"]
    total = 0
    for tf in glob.glob(os.path.join(story, "**", "*测试用例.md"), recursive=True):
        rel = os.path.relpath(tf, story)
        try:
            with open(tf, encoding="utf-8") as f:
                lines = f.read().split("\n")
        except Exception:
            continue
        total += 1
        for i, ln in enumerate(lines):
            s = ln.strip()
            m = re.match(r"^测试维度：(.+)$", s)
            if m and m.group(1) not in valid_dims:
                problems.append(f"[TC质量] {rel}: 测试维度非标准（「{m.group(1)}」不在标准 6 种封闭集内，须归一为单值）")
            mm = re.search(r'message-contains\("([^"]+)"\)', s)
            if mm and any(pt in mm.group(1) for pt in persistent_texts):
                problems.append(f"[TC质量] {rel}: message-contains 误用（持久文本「{mm.group(1)}」应用 element-text）")
            if "→ 预期：" in s:
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines) and "→ 断言：" not in lines[j]:
                    warns.append(f"[TC质量] {rel} 第{i+1}行: 预期后未紧跟测试点")
            m2 = re.match(r"^优先级：(P[0-9])$", s)
            if m2 and m2.group(1) not in valid_prio:
                problems.append(f"[TC质量] {rel}: 优先级非法：{m2.group(1)}")
    return total, problems, warns


def main():
    practices, story = load_paths()
    contracts = load_contracts(practices)
    skill = os.path.expanduser("~/.dsh/skills/qalore")

    print("=" * 60)
    print("qalore 契约一致性校验")
    print(f"  practices: {practices}")
    print(f"  story:     {story}")
    print(f"  contracts: {contracts['contracts_version']}")
    print("=" * 60)

    all_problems = []

    # 1. testpoint_seq 数据
    total, probs = check_testpoint_seq_data(story)
    print(f"\n[1] testpoint_seq 数据（{total} 模块）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 2. 断言类型数据
    used, probs = check_assertion_types(story, contracts)
    print(f"[2] 断言类型数据（{used} 种在用）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 3. testpoint_seq 副本语义
    probs = check_testpoint_seq_copies(practices, skill, contracts)
    print(f"[3] testpoint_seq 副本语义: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 4. 断言类型计数副本
    probs = check_assertion_type_copies(practices, skill, contracts)
    print(f"[4] 断言类型计数副本: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 5. 计数字段（tc_count / pending_count）
    total, probs = check_counting_formulas(story)
    print(f"[5] 计数字段（{total} 模块）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 6. ID 规则（tc_prefix / mm_short_id / TC ID）
    probs = check_id_rules(story, contracts)
    print(f"[6] ID 规则: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 7. index.json 版本一致性
    probs = check_index_version_consistency(practices, story)
    print(f"[7] index.json 版本一致性: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 8. 依赖登记一致性（prod 排除 / 秘密脱敏 / 写 mock 确认标记）
    total, probs = check_dependencies(story, contracts)
    print(f"[8] 依赖登记（{total} 个项目）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 9. 外部工具（probe 必填 + cli 探测）
    total, probs = check_external_tools(contracts)
    print(f"[9] 外部工具（{total} 个）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 10. @档位合法性
    total, probs = check_environment_qualifier(story)
    print(f"[10] @档位（{total} 处使用）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 11. audit 依赖图版本对齐（双螺旋版本锚点）
    total, probs = check_audit_alignment(practices)
    print(f"[11] audit 依赖图对齐: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 12. module_group 结构不变式（kind↔sub_modules↔tc_prefix 互斥）
    total, probs = check_module_group_structure(story)
    print(f"[12] module_group 结构（{total} 个容器）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 13. 断言语义检查（强字段短语=阻断 / 弱关键词=提示）
    total, sem_probs, sem_warns = check_assertion_semantics(story)
    print(f"[13] 断言语义（{total} 处）: {'✅' if not sem_probs else '❌ 阻断 ' + str(len(sem_probs)) + ' 处'}")
    all_problems.extend(sem_probs)

    # 14. data_fixtures + defects 结构一致性
    total, probs = check_data_fixtures_defects(story, contracts)
    print(f"[14] 资源/缺陷登记（{total} 个项目）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 15. 反向 schema 校验（幽灵字段）
    total, probs = check_reverse_schema(story)
    print(f"[15] 反向 schema（{total} 个项目）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 16. 定位表双向闭环（@句柄 ↔ locators.json）
    total, probs = check_locators(story)
    print(f"[16] 定位表闭环（{total} 个句柄）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 17. 能力验证状态（报告，非阻断）
    total, probs = check_capability_verification(story, practices)
    print(f"[17] 能力验证状态: {'已统计' if not probs else '❌'}")
    all_problems.extend(probs)

    # 18. 依赖图完整性（轻量版）
    total, probs = check_dependency_map_completeness(practices)
    print(f"[18] 依赖图完整性（{total} 个 capability）: {'✅' if not probs else '❌'}")
    all_problems.extend(probs)

    # 19. 用例质量校验（维度合法值/message-contains 误用/测试点紧跟/优先级合法值）
    total, tc_probs, tc_warns = check_tc_quality(story)
    print(f"[19] 用例质量（{total} 个 TC 文件）: {'✅' if not tc_probs else '❌ 阻断 ' + str(len(tc_probs)) + ' 处'}")
    all_problems.extend(tc_probs)
    sem_warns.extend(tc_warns)

    # 20. 企业级内容脱敏（enterprise 目录名不得出现在公共级文件）
    ecount, e_probs = check_enterprise_markers(practices, contracts)
    print(f"[20] 企业级脱敏（{ecount} 个企业目录）: {'✅' if not e_probs else '❌ 阻断 ' + str(len(e_probs)) + ' 处'}")
    all_problems.extend(e_probs)

    # 21. 模块粒度阈值（强提示：>400 须拆分 / >200 建议拆分 / 空壳；拆分是结构变更须用户确认，不阻断）
    gtotal, g_warns = check_module_granularity(story)
    print(f"[21] 模块粒度（{gtotal} 处强提示）: {'无提示' if not g_warns else '发现 ' + str(len(g_warns)) + ' 处（拆分须用户确认，不阻断）'}")

    print("\n" + "=" * 60)
    if sem_warns or g_warns:
        print("\n· 提示（非阻断，供人工复核）：")
        for w in sem_warns:
            print(f"  {w}")
        for w in g_warns:
            print(f"  {w}")
    if all_problems:
        print(f"\n❌ {len(all_problems)} 个问题：")
        for p in all_problems:
            print(f"  {p}")
        sys.exit(1)
    else:
        print("✅ 全部契约校验通过")
        sys.exit(0)


if __name__ == "__main__":
    main()
