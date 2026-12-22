// render-readme.mjs：README.md → README.html（派生工件，单一源 = README.md）
// 用法：node tools/render-readme.mjs [{repo_root}]   （默认 D:/work/qalore-git）
// 语义：README.md 变更后运行本脚本，重新生成 README.html，保证两视图同步，不手改 HTML。

import fs from 'node:fs';
import path from 'node:path';

const _arg = process.argv[2];
const root = (_arg && /[\\/:]/.test(_arg)) ? _arg : 'D:/work/qalore-git';
const mdPath = path.join(root, 'README.md');
const htmlPath = path.join(root, 'README.html');
const md = fs.readFileSync(mdPath, 'utf8');

function esc(s) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
function inline(s) {
  s = esc(s);
  s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/\*([^*]+)\*/g, '<em>$1</em>');
  s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, '<a href="$2">$1</a>');
  return s;
}

function renderTable(rows) {
  const data = rows.filter(r => !/^\s*\|[\s:|-]+\|\s*$/.test(r));
  if (data.length === 0) return '';
  let h = '<table>';
  data.forEach((r, idx) => {
    const cells = r.replace(/^\s*\|/, '').replace(/\|\s*$/, '').split('|').map(c => inline(c.trim()));
    const tag = idx === 0 ? 'th' : 'td';
    h += '<tr>' + cells.map(c => '<' + tag + '>' + c + '</' + tag + '>').join('') + '</tr>';
  });
  return h + '</table>';
}

const lines = md.split(/\r?\n/);
const out = [];
let i = 0;
while (i < lines.length) {
  const line = lines[i];
  if (/^\s*```/.test(line)) {
    i++;
    const buf = [];
    while (i < lines.length && !/^\s*```/.test(lines[i])) { buf.push(lines[i]); i++; }
    i++;
    out.push('<pre><code>' + esc(buf.join('\n')) + '</code></pre>');
    continue;
  }
  if (/^\s*\|/.test(line)) {
    const rows = [];
    while (i < lines.length && /^\s*\|/.test(lines[i])) { rows.push(lines[i]); i++; }
    out.push(renderTable(rows));
    continue;
  }
  let m = line.match(/^(#{1,6})\s+(.*)$/);
  if (m) { const lv = m[1].length; out.push('<h' + lv + '>' + inline(m[2]) + '</h' + lv + '>'); i++; continue; }
  if (/^\s*---+\s*$/.test(line)) { out.push('<hr>'); i++; continue; }
  if (/^\s*>/.test(line)) {
    const buf = [];
    while (i < lines.length && /^\s*>/.test(lines[i])) { buf.push(lines[i].replace(/^\s*>\s?/, '')); i++; }
    out.push('<blockquote>' + buf.map(inline).join('<br>') + '</blockquote>');
    continue;
  }
  m = line.match(/^\s*([-*]|\d+\.)\s+(.*)$/);
  if (m) {
    const ordered = /^\d+\./.test(m[1]);
    const tag = ordered ? 'ol' : 'ul';
    const buf = [];
    while (i < lines.length) {
      const mm = lines[i].match(/^\s*([-*]|\d+\.)\s+(.*)$/);
      if (mm) { buf.push('<li>' + inline(mm[2]) + '</li>'); i++; }
      else if (lines[i].trim() === '') { i++; }
      else break;
    }
    out.push('<' + tag + '>' + buf.join('') + '</' + tag + '>');
    continue;
  }
  if (line.trim() === '') { i++; continue; }
  out.push('<p>' + inline(line) + '</p>');
  i++;
}

const body = out.join('\n');
const cssLines = [
  ':root{--bg:#0f172a;--panel:#1e293b;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8;--line:#334155;--code:#0b1220}',
  '*{margin:0;padding:0;box-sizing:border-box}',
  'body{font-family:-apple-system,"PingFang SC","Microsoft YaHei","Segoe UI",sans-serif;background:var(--bg);color:var(--text);line-height:1.8;-webkit-font-smoothing:antialiased}',
  '.wrap{max-width:960px;margin:0 auto;padding:48px 32px 96px}',
  'h1{font-size:40px;font-weight:800;letter-spacing:-1px;margin:32px 0 16px;padding-bottom:12px;border-bottom:1px solid var(--line)}',
  'h2{font-size:28px;font-weight:700;margin:40px 0 16px;color:var(--accent)}',
  'h3{font-size:20px;font-weight:600;margin:28px 0 12px}',
  'h4{font-size:17px;font-weight:600;margin:20px 0 8px}',
  'p{margin:12px 0}',
  'a{color:var(--accent);text-decoration:none;border-bottom:1px solid transparent}',
  'a:hover{border-bottom-color:var(--accent)}',
  'code{font-family:"SFMono-Regular",Consolas,monospace;background:var(--code);padding:2px 6px;border-radius:5px;font-size:0.9em;color:#7dd3fc}',
  'pre{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:18px;overflow-x:auto;margin:16px 0}',
  'pre code{background:none;padding:0;color:#cbd5e1}',
  'table{border-collapse:collapse;width:100%;margin:16px 0;font-size:15px}',
  'th,td{border:1px solid var(--line);padding:10px 14px;text-align:left}',
  'th{background:var(--panel);color:var(--accent);font-weight:600}',
  'tr:nth-child(even) td{background:rgba(255,255,255,0.02)}',
  'blockquote{border-left:4px solid var(--accent);padding:8px 18px;margin:16px 0;color:var(--muted);background:var(--panel);border-radius:0 8px 8px 0}',
  'ul,ol{margin:12px 0 12px 28px}',
  'li{margin:6px 0}',
  'hr{border:none;border-top:1px solid var(--line);margin:32px 0}',
  'strong{color:#fff}',
];
const css = cssLines.join('\n');
const html = '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="UTF-8">\n<meta name="viewport" content="width=device-width, initial-scale=1.0">\n<title>qalore — 全栈测试工程师网关</title>\n<style>' + css + '</style>\n</head>\n<body><div class="wrap">' + body + '</div></body>\n</html>\n';
fs.writeFileSync(htmlPath, html, 'utf8');
console.log('generated ' + htmlPath + ' (body ' + body.length + ' chars)');
