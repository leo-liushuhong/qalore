// qalore 同步脚本：唯一真源（live）→ GitHub（qalore.git + audit.git）
// 用法：在有网络的环境运行（本机 pwsh/python 无网络，用 cua_run_code 或浏览器 fetch）
// 前置：~/.dsh/qalore-config.json 已配置；{repo_root}/.github-token 存在（Bearer token，需 repo 权限）
// 语义：content-diff —— 仅内容变化的文件推新 commit，内容相同的文件跳过（保留原 commit）

import fs from 'node:fs';
import path from 'node:path';

const OWNER = 'leo-liushuhong';
const REPO_ROOT = process.argv[2] || 'D:/work/qalore-git';
const DSH_HOME = process.env.DSH_HOME || 'C:/Users/EDY/.dsh';
const SKILL_DIR = path.join(DSH_HOME, 'skills', 'qalore');

const config = JSON.parse(fs.readFileSync(path.join(DSH_HOME, 'qalore-config.json'), 'utf8'));
const PRACTICES = config.practices_path;
const AUDIT = config.audit_path;
const TOKEN = fs.readFileSync(path.join(REPO_ROOT, '.github-token'), 'utf8').trim();
const VERSION = JSON.parse(fs.readFileSync(path.join(PRACTICES, 'index.json'), 'utf8')).version;

const HEADERS = {
  'Authorization': 'Bearer ' + TOKEN,
  'Accept': 'application/vnd.github+json',
  'X-GitHub-Api-Version': '2022-11-28',
  'User-Agent': 'qalore-sync',
  'Content-Type': 'application/json',
};

// 递归枚举文件（排除 .DS_Store + 指定目录）
function walk(dir, base, out, excludeDirs = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    if (e.name === '.DS_Store') continue;
    const rel = base ? base + '/' + e.name : e.name;
    if (e.isDirectory()) {
      if (excludeDirs.includes(e.name)) continue;
      walk(path.join(dir, e.name), rel, out, excludeDirs);
    } else {
      out.push({ repo: 'qalore', path: rel, local: path.join(dir, e.name) });
    }
  }
}

// 企业级排除名（与 .gitignore 的 practices/{企业}/ 一致）
const ENTERPRISE_DIRS = ['玩点科技'];

const files = [];
walk(SKILL_DIR, 'qalore', files);
walk(PRACTICES, 'practices', files, ENTERPRISE_DIRS);
for (const f of ['qalore.manifest.json', 'qalore-bootstrap.md', 'agents.json', 'README.md', 'README.html', '.gitignore', 'story-template/README.md', 'story-template/index.json']) {
  files.push({ repo: 'qalore', path: f, local: path.join(REPO_ROOT, f) });
}
for (const f of ['qalore-audit/dependency-map.md', 'qalore-audit/issue-taxonomy.md', 'qalore-audit-design-philosophy.md', 'README.md']) {
  files.push({ repo: 'audit', path: f, local: path.join(AUDIT, f) });
}

const message = `sync: qalore v${VERSION}`;
let pushed = 0, skipped = 0;
const failed = [];
for (const f of files) {
  const localB64 = fs.readFileSync(f.local).toString('base64');
  const url = `https://api.github.com/repos/${OWNER}/${f.repo}/contents/${f.path}`;
  try {
    const g = await fetch(url, { headers: HEADERS });
    if (g.status === 200) {
      const gj = await g.json();
      if (gj.content && gj.content.replace(/\n/g, '') === localB64) { skipped++; continue; }
      const r = await fetch(url, { method: 'PUT', headers: HEADERS, body: JSON.stringify({ message, content: localB64, sha: gj.sha }) });
      (r.status === 200 || r.status === 201) ? pushed++ : failed.push([f.path, r.status]);
    } else if (g.status === 404) {
      const r = await fetch(url, { method: 'PUT', headers: HEADERS, body: JSON.stringify({ message, content: localB64 }) });
      (r.status === 200 || r.status === 201) ? pushed++ : failed.push([f.path, r.status]);
    } else {
      failed.push([f.path, 'GET-' + g.status]);
    }
  } catch (e) {
    failed.push([f.path, String(e).slice(0, 60)]);
  }
  await new Promise(r => setTimeout(r, 30));
}
console.log(`同步完成：total=${files.length} pushed=${pushed} skipped=${skipped} failed=${failed.length}`);
if (failed.length) console.log('失败清单：', JSON.stringify(failed));
