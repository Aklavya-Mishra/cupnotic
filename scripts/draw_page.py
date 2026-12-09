#!/usr/bin/env python3
"""
Local lucky-draw page: draws/index.html, built from the draw records in draws/.

Shows every draw (newest first): winner, draw code, who entered, who was left out and why, a "check this
draw" button that recomputes the winner in the browser, and a "paid" tick kept in the browser.
The page holds usernames, so it lives in the gitignored draws/ folder and is never published.
draw.py pick rebuilds it after each draw.

  python scripts/draw_page.py          # rebuild and print the path
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRAWS = ROOT / "draws"
sys.path.insert(0, str(ROOT / "new_formats"))


def mask(u):
    """Same partly hidden form the clip uses (kept in step with new_formats/fmt_draw.py)."""
    core = u.strip("._"); lead = u[:len(u) - len(u.lstrip("._"))]; trail = u[len(u.rstrip("._")):]
    if not core:
        return u[:1] + "***"
    k = 3 if len(core) >= 8 else (2 if len(core) >= 5 else 1)
    return lead + core[:k] + "***" + (core[-k:] if len(core) > 2 * k else "") + trail


def records():
    out = []
    for f in sorted(DRAWS.glob("*.json")) if DRAWS.exists() else []:
        r = json.loads(f.read_text(encoding="utf-8"))
        r["_file"] = f.name
        r["_shown"] = mask(r["winner"]) if r.get("winner") else None
        out.append(r)
    real = [r for r in out if r.get("date") != "demo"]
    demo = [r for r in out if r.get("date") == "demo"]
    real.sort(key=lambda r: (r.get("date", ""), r["_file"]), reverse=True)
    return real + demo


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cupnotic lucky draws</title>
<style>
  :root { --bg:#0f0d17; --card:#1a1726; --line:#2d2840; --ink:#f3f0fa; --dim:#9a93b0; --gold:#ffd25a; --pink:#ff5a8c; --ok:#5fd38d; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
  header { padding:28px 32px 8px; max-width:1000px; margin:auto; }
  h1 { margin:0; font-size:26px; }
  .sub { color:var(--dim); margin-top:4px; }
  .stats { display:flex; gap:12px; flex-wrap:wrap; margin:18px 0 6px; }
  .stat { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:12px 16px; min-width:140px; }
  .stat b { display:block; font-size:22px; }
  .stat span { color:var(--dim); font-size:13px; }
  main { max-width:1000px; margin:auto; padding:8px 32px 48px; }
  .draw { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px 20px; margin:14px 0; }
  .top { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; align-items:baseline; }
  .date { font-weight:700; font-size:17px; }
  .reel { color:var(--dim); }
  .tag { font-size:12px; padding:2px 8px; border-radius:99px; border:1px solid var(--line); color:var(--dim); margin-left:6px; }
  .winner { margin:12px 0 4px; font-size:20px; }
  .winner b { color:var(--gold); }
  .none { color:var(--pink); font-weight:700; }
  .shown { color:var(--dim); font-size:13px; }
  .nums { display:flex; gap:18px; flex-wrap:wrap; color:var(--dim); font-size:13px; margin:8px 0; }
  .nums b { color:var(--ink); }
  details { margin-top:8px; }
  summary { cursor:pointer; color:var(--dim); }
  .lists { display:grid; grid-template-columns:repeat(auto-fit, minmax(210px, 1fr)); gap:12px; margin-top:10px; }
  .list h4 { margin:0 0 4px; font-size:13px; color:var(--dim); font-weight:600; }
  .list ul { margin:0; padding-left:18px; }
  .list li.win { color:var(--gold); font-weight:600; }
  .actions { display:flex; gap:14px; align-items:center; flex-wrap:wrap; margin-top:12px; }
  button { background:#2b2542; color:var(--ink); border:1px solid #4a4170; border-radius:9px; padding:7px 12px; cursor:pointer; font:inherit; }
  button:hover { background:#383058; }
  .verify { font-size:13px; }
  .verify.ok { color:var(--ok); } .verify.bad { color:var(--pink); }
  code { color:var(--dim); font-size:12px; word-break:break-all; }
  label { color:var(--dim); cursor:pointer; }
  .empty { color:var(--dim); padding:40px 0; text-align:center; }
</style>
</head>
<body>
<header>
  <h1>🏆 Cupnotic lucky draws</h1>
  <div class="sub">Private page on this PC (holds usernames). Built from <code>draws/*.json</code>; rebuilt after every <code>draw.py pick</code>.</div>
  <div class="stats" id="stats"></div>
</header>
<main id="list"></main>
<script id="data" type="application/json">__DATA__</script>
<script>
const draws = JSON.parse(document.getElementById('data').textContent);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

async function recompute(r) {
  const names = [...r.entrants].sort();
  const bytes = new TextEncoder().encode(names.join('\n') + '\n' + r.reel);
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  const hex = [...new Uint8Array(hash)].map(b => b.toString(16).padStart(2, '0')).join('');
  return { code: hex, winner: names[Number(BigInt('0x' + hex) % BigInt(names.length))] };
}

function list(title, items, win) {
  const box = el('div', 'list'); box.append(el('h4', null, `${title} (${items.length})`));
  const ul = el('ul');
  if (!items.length) ul.append(el('li', null, '—'));
  for (const u of items) { const li = el('li', u === win ? 'win' : null, '@' + u); ul.append(li); }
  box.append(ul); return box;
}

const real = draws.filter(r => r.date !== 'demo');
const winners = real.filter(r => r.winner);
const paid = winners.filter(r => localStorage.getItem('paid:' + r._file) === '1');
const stats = document.getElementById('stats');
for (const [v, k] of [[real.length, 'draws run'], [winners.length, 'winners'], [`₹${winners.reduce((s, r) => s + r.prize, 0)}`, 'prizes won'],
                     [`${paid.length}/${winners.length}`, 'paid']]) {
  const s = el('div', 'stat'); s.append(el('b', null, v), el('span', null, k)); stats.append(s);
}

const main = document.getElementById('list');
if (!draws.length) main.append(el('div', 'empty', 'No draws yet. Run: python scripts/draw.py pick --followers zorcha_audience.csv'));
for (const r of draws) {
  const card = el('section', 'draw');
  const top = el('div', 'top');
  const left = el('div'); left.append(el('span', 'date', r.date === 'demo' ? 'Demo' : r.date), el('span', 'reel', '  ·  ' + r.reel));
  if (r.date === 'demo') left.append(el('span', 'tag', 'fake entrants'));
  top.append(left, el('span', 'reel', `prize ₹${r.prize}`)); card.append(top);

  const w = el('div', 'winner');
  if (r.winner) { w.append('Winner: ', el('b', null, '@' + r.winner)); w.append(el('div', 'shown', `In the clip: @${r._shown} (full name only with --show-name, after they agree)`)); }
  else w.append(el('span', 'none', (r.correct || 0) > 0 ? `No eligible entries: ${r.correct} correct, none following` : 'No correct answers'));
  card.append(w);

  const n = el('div', 'nums');
  for (const [k, v] of [['commenters', r.commenters], ['correct', r.correct ?? '—'], ['entries', r.entrants.length],
                        ['not following', (r.not_following || []).length], ['cutoff', r.cutoff ? new Date(r.cutoff).toLocaleString() : '—']]) {
    const s = el('span'); s.append(k + ': ', el('b', null, String(v))); n.append(s);
  }
  card.append(n);

  const det = el('details'); det.append(el('summary', null, 'Who entered and who was left out'));
  const lists = el('div', 'lists');
  lists.append(list('Entries', r.entrants, r.winner), list('Correct but not following', r.not_following || []),
               list('Skipped by hand (--skip)', r.skipped || []),
               list('Previous winner sat out', r.previous_winner_left_out ? [r.previous_winner_left_out] : []));
  det.append(lists); card.append(det);

  const act = el('div', 'actions');
  if (r.winner) {
    const btn = el('button', null, 'Check this draw'); const out = el('span', 'verify');
    btn.onclick = async () => {
      try {
        const v = await recompute(r);
        const ok = v.code === r.code && v.winner === r.winner;
        out.className = 'verify ' + (ok ? 'ok' : 'bad');
        out.textContent = ok ? `✓ Recomputed: same code and same winner (@${v.winner})` : `✗ Mismatch: got @${v.winner}, code ${v.code.slice(0, 10)}`;
      } catch (e) { out.className = 'verify bad'; out.textContent = 'Could not check here: ' + e.message; }
    };
    const lab = el('label'); const cb = el('input'); cb.type = 'checkbox';
    cb.checked = localStorage.getItem('paid:' + r._file) === '1';
    cb.onchange = () => { localStorage.setItem('paid:' + r._file, cb.checked ? '1' : '0'); location.reload(); };
    lab.append(cb, ' Paid by UPI');
    act.append(btn, out, lab);
  }
  card.append(act);
  if (r.code) card.append(el('code', null, 'draw code ' + r.code));
  main.append(card);
}
</script>
</body>
</html>
"""


def build():
    DRAWS.mkdir(exist_ok=True)
    data = json.dumps(records(), ensure_ascii=False).replace("</", "<\\/")
    path = DRAWS / "index.html"
    path.write_text(PAGE.replace("__DATA__", data), encoding="utf-8")
    return path


if __name__ == "__main__":
    print(build())
