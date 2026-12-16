#!/usr/bin/env python3
"""
qalore 云效（Yunxiao）附件上传工具。

通过云效 MCP（streamable-http）上传本地截图/附件到工作项（bug/需求），
并可选更新工作项描述嵌入截图。供 qalore 的 qa-audit / 缺陷登记流程复用。

安全设计：
    - TLS 证书验证默认开启（不关闭），仅 --insecure 显式降级
    - 凭证不硬编码，按优先级解析：--token 参数 > 环境变量 YUNXIAO_MCP_TOKEN > DSH 的 cordis.patch.yml
    - 组织 ID 必填参数（--organization-id，从 story dependencies.json 读取），MCP 端点读环境变量 YUNXIAO_MCP_URL——真实业务值一律外部注入，practices 脚本不硬编码
    - 超时 + 指数退避重试（网络瞬时故障自动恢复）

用法：
    # 仅上传截图（返回 fileIdentifier，供外部复用）
    python3 yunxiao-upload-attachment.py --work-item-id <id> --images a.png b.jpg

    # 上传并更新工作项描述（把截图嵌入描述顶部）
    python3 yunxiao-upload-attachment.py --work-item-id <id> --images a.png b.jpg \
        --description "【问题现象】..." --organization-id <orgId>

依赖：仅 Python 标准库（json/base64/urllib/ssl/re），无需第三方包。

退出码：0=成功；1=参数错误；2=凭证缺失；3=上传/更新失败。
"""

import argparse
import base64
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

MCP_URL = os.environ.get("YUNXIAO_MCP_URL", "")  # 云效 MCP 端点，环境变量注入，不硬编码
TIMEOUT = 60          # 单次请求超时（秒）
MAX_RETRY = 3         # 网络错误重试次数
BASE_BACKOFF = 2.0    # 重试退避基数（秒）

_id_seq = 0


# ---------------------------------------------------------------------------
# 凭证解析（不硬编码 token）
# ---------------------------------------------------------------------------

def resolve_token(cli_token):
    """按优先级解析云效 MCP 凭证：CLI 参数 > 环境变量 > DSH cordis.patch.yml。"""
    if cli_token:
        return cli_token.strip()
    env_token = os.environ.get("YUNXIAO_MCP_TOKEN", "").strip()
    if env_token:
        return env_token
    return _extract_token_from_cordis()


def _extract_token_from_cordis():
    """从 DSH 的 cordis.patch.yml 解析 yunxiao-mcp 的 Bearer token（DSH 环境自动发现）。"""
    profile_dir = os.environ.get("DSH_PROFILE_DIR")
    if not profile_dir:
        return ""
    patch_file = os.path.join(profile_dir, "cordis.patch.yml")
    if not os.path.isfile(patch_file):
        return ""
    try:
        with open(patch_file, encoding="utf-8") as f:
            content = f.read()
    except OSError:
        return ""
    m = re.search(r"Authorization:\s*['\"]?Bearer\s+([A-Za-z0-9_\-\.]+)", content)
    return m.group(1) if m else ""


# ---------------------------------------------------------------------------
# MCP JSON-RPC 调用（带重试）
# ---------------------------------------------------------------------------

def _next_id():
    global _id_seq
    _id_seq += 1
    return _id_seq


def _build_ssl_context(insecure):
    if not insecure:
        return None  # 默认证书验证
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def mcp_call(method, params, token, insecure=False):
    """调用云效 MCP 端点（streamable-http / JSON-RPC 2.0），网络错误自动重试。"""
    mid = _next_id()
    body = json.dumps(
        {"jsonrpc": "2.0", "id": mid, "method": method, "params": params}
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + token,
        "Accept": "application/json, text/event-stream",
    }
    last_err = None
    for attempt in range(1, MAX_RETRY + 1):
        try:
            req = urllib.request.Request(MCP_URL, data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=TIMEOUT,
                                        context=_build_ssl_context(insecure)) as resp:
                raw = resp.read().decode("utf-8")
            return _parse_jsonrpc(raw, mid)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last_err = e
            if attempt < MAX_RETRY:
                time.sleep(BASE_BACKOFF * attempt)
    raise RuntimeError(
        f"MCP 调用失败（{method}，重试 {MAX_RETRY} 次）：{type(last_err).__name__}: {last_err}"
    )


def _parse_jsonrpc(raw, mid):
    """解析 JSON-RPC 响应，剥离 SSE 的 'data: ' 前缀。"""
    text = raw.strip()
    payload = None
    for ln in text.splitlines():
        s = ln.strip()
        if not s:
            continue
        if s.startswith("data:"):
            payload = s[5:].strip()
        else:
            payload = s
    try:
        obj = json.loads(payload)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"JSON-RPC 响应解析失败：{e}\n原始响应：{raw[:500]}")
    if obj.get("id") != mid:
        raise RuntimeError(f"JSON-RPC id 不匹配：期望 {mid}，实际 {obj.get('id')}")
    if "error" in obj:
        raise RuntimeError(f"MCP 返回错误：{json.dumps(obj['error'], ensure_ascii=False)}")
    return obj.get("result")


def call_tool(token, tool_name, arguments, insecure=False):
    """调用 MCP 工具，返回云效 text 内容解析后的对象。"""
    result = mcp_call("tools/call", {"name": tool_name, "arguments": arguments},
                      token, insecure)
    content = result.get("content", [])
    if not content:
        raise RuntimeError(f"工具 {tool_name} 返回空 content")
    text = content[0].get("text", "")
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


# ---------------------------------------------------------------------------
# 业务封装
# ---------------------------------------------------------------------------

def upload_attachment(token, org_id, work_item_id, image_path, insecure=False):
    """上传单张截图，返回 (fileIdentifier, embedMarkdown)。"""
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"截图文件不存在：{image_path}")
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    filename = os.path.basename(image_path)
    data = call_tool(token, "create_workitem_attachment", {
        "organizationId": org_id,
        "workItemId": work_item_id,
        "fileContent": b64,
        "fileName": filename,
    }, insecure)
    if not isinstance(data, dict):
        raise RuntimeError(f"上传返回异常：{str(data)[:200]}")
    return data.get("id"), data.get("embedMarkdown", "")


def update_description(token, org_id, work_item_id, description, insecure=False):
    """更新工作项描述（MARKDOWN 格式）。"""
    return call_tool(token, "update_work_item", {
        "organizationId": org_id,
        "workItemId": work_item_id,
        "updateWorkItemFields": {
            "description": description,
            "formatType": "MARKDOWN",
        },
    }, insecure)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main(argv):
    p = argparse.ArgumentParser(
        description="qalore 云效附件上传工具（上传截图并可选嵌入工作项描述）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--work-item-id", required=True, help="工作项 ID（bug/需求的 workItemId）")
    p.add_argument("--images", nargs="+", required=True, help="截图/附件路径（可多个，空格分隔）")
    p.add_argument("--description", default=None, help="可选：更新工作项描述的文字（截图自动嵌入顶部）")
    p.add_argument("--organization-id", required=True, help="组织 ID（必填，从 story dependencies.json 读取，不硬编码）")
    p.add_argument("--token", default=None, help="云效 MCP Bearer token（默认读环境变量/DSH 配置）")
    p.add_argument("--insecure", action="store_true", help="显式关闭 TLS 证书验证（默认开启，不推荐）")
    args = p.parse_args(argv)

    token = resolve_token(args.token)
    if not token:
        print("❌ 未找到云效 MCP 凭证。请设置环境变量 YUNXIAO_MCP_TOKEN 或用 --token 传入。",
              file=sys.stderr)
        return 2
    if not MCP_URL:
        print("❌ 未找到云效 MCP 端点。请设置环境变量 YUNXIAO_MCP_URL。",
              file=sys.stderr)
        return 2

    uploaded = []
    for img in args.images:
        try:
            fid, md = upload_attachment(token, args.organization_id,
                                        args.work_item_id, img, args.insecure)
            uploaded.append((img, fid, md))
            print(f"✅ 上传成功：{img} → fileIdentifier={fid}")
        except Exception as e:
            print(f"❌ 上传失败：{img} → {e}", file=sys.stderr)
            return 3

    if args.description:
        img_md = "\n".join(md for _, _, md in uploaded if md)
        full_desc = img_md + "\n\n" + args.description
        try:
            update_description(token, args.organization_id,
                               args.work_item_id, full_desc, args.insecure)
            print(f"✅ 描述已更新（嵌入 {len(uploaded)} 张截图）")
        except Exception as e:
            print(f"❌ 描述更新失败：{e}", file=sys.stderr)
            return 3

    print("\n# 上传结果（fileIdentifier 可复用于后续嵌入）")
    for img, fid, md in uploaded:
        print(f"{img}\t{fid}\t{md}")

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
