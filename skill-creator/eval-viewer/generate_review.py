#!/usr/bin/env python3
"""
Eval Viewer for skill-creator — generates a self-contained HTML review page.
Usage:
  python3 generate_review.py <workspace/iteration-N> --skill-name "my-skill" [--benchmark benchmark.json] [--previous-workspace iteration-N-1] [--static output.html]
"""

import argparse
import json
import os
import glob
import webbrowser
import http.server
import threading
import socket
from pathlib import Path
from datetime import datetime

def find_eval_dirs(iteration_dir):
    """Find all eval directories, return sorted list of (eval_id, eval_name, path)."""
    evals = []
    for d in sorted(Path(iteration_dir).iterdir()):
        if d.is_dir() and d.name.startswith("eval-"):
            evals.append(d)
    return evals

def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except:
        return None

def read_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except:
        return None

def read_html_output(run_dir):
    """Find the main HTML output in a run directory."""
    outputs_dir = run_dir / "outputs"
    if not outputs_dir.exists():
        return None
    for f in outputs_dir.glob("*.html"):
        return read_file(f)
    return None

def build_review_data(iteration_dir, previous_dir=None):
    """Build the full review data structure."""
    eval_dirs = find_eval_dirs(iteration_dir)
    reviews = []

    for eval_dir in eval_dirs:
        eval_meta = read_json(eval_dir / "eval_metadata.json") or {}
        eval_name = eval_meta.get("eval_name", eval_dir.name)
        prompt = eval_meta.get("prompt", "")
        assertions = eval_meta.get("assertions", [])

        # Find run configurations
        runs = {}
        for run_type in ["with_skill", "without_skill", "old_skill"]:
            run_dir = eval_dir / run_type
            if run_dir.exists():
                html_output = read_html_output(run_dir)
                grading = read_json(run_dir / "grading.json")
                timing = read_json(run_dir / "timing.json")
                runs[run_type] = {
                    "html_output": html_output,
                    "grading": grading,
                    "timing": timing,
                }

        # Previous iteration outputs
        prev_outputs = {}
        if previous_dir:
            prev_eval_dir = Path(previous_dir) / eval_dir.name
            for run_type in ["with_skill", "without_skill"]:
                prev_run = prev_eval_dir / run_type
                if prev_run.exists():
                    prev_outputs[run_type] = read_html_output(prev_run)

        reviews.append({
            "eval_name": eval_name,
            "eval_dir": eval_dir.name,
            "prompt": prompt,
            "assertions": assertions,
            "runs": runs,
            "prev_outputs": prev_outputs,
        })

    return reviews

def build_html(reviews, skill_name, benchmark_data, iteration_dir):
    """Build the complete review HTML."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # Serialize reviews (escape HTML outputs for embedding)
    import html as html_module
    reviews_json = json.dumps(reviews, ensure_ascii=False, default=str)

    benchmark_html = ""
    if benchmark_data:
        benchmark_html = build_benchmark_html(benchmark_data)

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Eval Review — {html_module.escape(skill_name)}</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
  :root {{
    --bg: #0f0f14; --surface: #1a1a24; --border: #2a2a38;
    --accent: #6c63ff; --green: #00d4aa; --red: #ff4757; --yellow: #ffa502;
    --text: #e8e8f0; --muted: #888;
    --radius: 10px;
  }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Inter', sans-serif; background: var(--bg); color: var(--text); min-height: 100vh; }}

  /* TABS */
  .main-tabs {{ display: flex; gap: 0; border-bottom: 1px solid var(--border); background: var(--surface); padding: 0 24px; }}
  .main-tab {{ padding: 14px 24px; cursor: pointer; color: var(--muted); font-size: 0.9rem; font-weight: 500; border-bottom: 2px solid transparent; transition: all 0.2s; }}
  .main-tab.active {{ color: var(--accent); border-bottom-color: var(--accent); }}

  /* HEADER */
  .header {{ background: var(--surface); border-bottom: 1px solid var(--border); padding: 16px 24px; display: flex; align-items: center; justify-content: space-between; }}
  .header h1 {{ font-size: 1.1rem; font-weight: 600; }}
  .header .meta {{ font-size: 0.8rem; color: var(--muted); }}

  /* OUTPUTS TAB */
  .outputs-layout {{ display: grid; grid-template-columns: 280px 1fr; height: calc(100vh - 100px); }}
  .eval-list {{ border-right: 1px solid var(--border); overflow-y: auto; background: var(--surface); }}
  .eval-item {{ padding: 14px 16px; cursor: pointer; border-bottom: 1px solid var(--border); transition: background 0.15s; }}
  .eval-item:hover {{ background: rgba(108,99,255,0.08); }}
  .eval-item.active {{ background: rgba(108,99,255,0.15); border-left: 3px solid var(--accent); }}
  .eval-item-name {{ font-size: 0.85rem; font-weight: 600; margin-bottom: 4px; }}
  .eval-item-score {{ font-size: 0.75rem; color: var(--muted); }}

  .detail-pane {{ overflow-y: auto; padding: 24px; display: flex; flex-direction: column; gap: 20px; }}

  .prompt-box {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 16px; }}
  .prompt-box h3 {{ font-size: 0.75rem; text-transform: uppercase; letter-spacing: 1px; color: var(--muted); margin-bottom: 8px; }}
  .prompt-text {{ font-size: 0.9rem; line-height: 1.6; white-space: pre-wrap; }}

  .runs-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .run-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; }}
  .run-header {{ padding: 12px 16px; background: rgba(255,255,255,0.04); border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; }}
  .run-label {{ font-size: 0.8rem; font-weight: 600; }}
  .run-label.with {{ color: var(--green); }}
  .run-label.without {{ color: var(--yellow); }}
  .run-score {{ font-size: 0.75rem; padding: 2px 8px; border-radius: 20px; }}
  .run-score.pass {{ background: rgba(0,212,170,0.15); color: var(--green); }}
  .run-score.fail {{ background: rgba(255,71,87,0.15); color: var(--red); }}

  .iframe-container {{ position: relative; height: 400px; overflow: hidden; }}
  iframe {{ width: 100%; height: 100%; border: none; background: white; }}
  .no-output {{ display: flex; align-items: center; justify-content: center; height: 200px; color: var(--muted); font-size: 0.9rem; }}

  .assertions-list {{ padding: 12px 16px; display: flex; flex-direction: column; gap: 6px; }}
  .assertion {{ display: flex; align-items: flex-start; gap: 8px; font-size: 0.8rem; }}
  .assertion .icon {{ flex-shrink: 0; margin-top: 1px; }}
  .assertion.pass .icon::before {{ content: '✓'; color: var(--green); font-weight: 700; }}
  .assertion.fail .icon::before {{ content: '✗'; color: var(--red); font-weight: 700; }}
  .assertion .evidence {{ color: var(--muted); margin-left: 4px; }}

  /* FEEDBACK */
  .feedback-section {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 16px; }}
  .feedback-section h3 {{ font-size: 0.75rem; text-transform: uppercase; letter-spacing: 1px; color: var(--muted); margin-bottom: 10px; }}
  .feedback-section textarea {{
    width: 100%; min-height: 80px; background: var(--bg); border: 1px solid var(--border);
    border-radius: 6px; color: var(--text); padding: 10px 12px; font-size: 0.88rem;
    font-family: inherit; resize: vertical; outline: none;
  }}
  .feedback-section textarea:focus {{ border-color: var(--accent); }}

  .nav-buttons {{ display: flex; gap: 10px; align-items: center; }}
  .btn {{ padding: 8px 18px; border-radius: 6px; border: none; cursor: pointer; font-size: 0.85rem; font-weight: 500; transition: all 0.2s; }}
  .btn-primary {{ background: var(--accent); color: white; }}
  .btn-primary:hover {{ opacity: 0.85; }}
  .btn-secondary {{ background: transparent; border: 1px solid var(--border); color: var(--text); }}
  .btn-secondary:hover {{ border-color: var(--accent); }}
  .btn-submit {{ background: var(--green); color: #000; }}
  .btn-submit:hover {{ opacity: 0.85; }}

  /* BENCHMARK TAB */
  #benchmark-tab {{ padding: 24px; display: none; }}
  .benchmark-table {{ width: 100%; border-collapse: collapse; margin-bottom: 24px; }}
  .benchmark-table th {{ text-align: left; padding: 10px 14px; border-bottom: 2px solid var(--border); font-size: 0.78rem; text-transform: uppercase; letter-spacing: 1px; color: var(--muted); }}
  .benchmark-table td {{ padding: 10px 14px; border-bottom: 1px solid var(--border); font-size: 0.88rem; }}
  .benchmark-table tr:hover td {{ background: rgba(255,255,255,0.02); }}
  .pass-rate {{ font-weight: 700; }}
  .pass-rate.high {{ color: var(--green); }}
  .pass-rate.med {{ color: var(--yellow); }}
  .pass-rate.low {{ color: var(--red); }}
  .analyst-notes {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 20px; }}
  .analyst-notes h3 {{ font-size: 0.9rem; font-weight: 600; margin-bottom: 12px; color: var(--accent); }}
  .analyst-notes ul {{ list-style: none; display: flex; flex-direction: column; gap: 8px; }}
  .analyst-notes li {{ font-size: 0.88rem; color: var(--muted); padding-left: 16px; position: relative; }}
  .analyst-notes li::before {{ content: '→'; position: absolute; left: 0; color: var(--accent); }}
</style>
</head>
<body>

<div class="header">
  <div>
    <h1>📊 Eval Review — {html_module.escape(skill_name)}</h1>
    <div class="meta">Сгенерировано {now} · {len(reviews)} тестов</div>
  </div>
  <button class="btn btn-submit" onclick="submitAllFeedback()">Сохранить фидбек ↓</button>
</div>

<div class="main-tabs">
  <div class="main-tab active" onclick="showMainTab('outputs', this)">Outputs</div>
  <div class="main-tab" onclick="showMainTab('benchmark', this)">Benchmark</div>
</div>

<div id="outputs-tab">
  <div class="outputs-layout">
    <div class="eval-list" id="eval-list"></div>
    <div class="detail-pane" id="detail-pane"></div>
  </div>
</div>

<div id="benchmark-tab">
  {benchmark_html}
</div>

<script>
const REVIEWS = {reviews_json};
let currentIdx = 0;
const feedback = {{}};

function showMainTab(name, el) {{
  document.querySelectorAll('.main-tab').forEach(t => t.classList.remove('active'));
  el.classList.add('active');
  document.getElementById('outputs-tab').style.display = name === 'outputs' ? '' : 'none';
  document.getElementById('benchmark-tab').style.display = name === 'benchmark' ? 'block' : 'none';
}}

function buildEvalList() {{
  const list = document.getElementById('eval-list');
  list.innerHTML = REVIEWS.map((r, i) => {{
    const ws = r.runs['with_skill'];
    const score = ws?.grading ? getScore(ws.grading) : '—';
    return `<div class="eval-item${{i===0?' active':''}}" onclick="showEval(${{i}}, this)">
      <div class="eval-item-name">${{r.eval_name}}</div>
      <div class="eval-item-score">${{score}}</div>
    </div>`;
  }}).join('');
}}

function getScore(grading) {{
  if (!grading?.expectations) return '—';
  const passed = grading.expectations.filter(e => e.passed).length;
  return `${{passed}}/${{grading.expectations.length}} passed`;
}}

function showEval(idx, el) {{
  currentIdx = idx;
  document.querySelectorAll('.eval-item').forEach(e => e.classList.remove('active'));
  if (el) el.classList.add('active');
  const r = REVIEWS[idx];
  const pane = document.getElementById('detail-pane');

  const runsHtml = Object.entries(r.runs).map(([type, run]) => {{
    const label = type === 'with_skill' ? 'С скиллом' : type === 'without_skill' ? 'Без скилла' : 'Старый скилл';
    const cls = type === 'with_skill' ? 'with' : 'without';
    const score = run.grading ? getScore(run.grading) : '—';
    const scoreClass = run.grading ? (run.grading.expectations?.filter(e=>e.passed).length === run.grading.expectations?.length ? 'pass' : 'fail') : '';
    const iframeHtml = run.html_output
      ? `<div class="iframe-container"><iframe srcdoc="${{escapeAttr(run.html_output)}}"></iframe></div>`
      : `<div class="no-output">Нет вывода</div>`;
    const assertionsHtml = run.grading?.expectations?.map(e =>
      `<div class="assertion ${{e.passed?'pass':'fail'}}"><span class="icon"></span><span>${{e.text}}<span class="evidence"> — ${{e.evidence||''}}</span></span></div>`
    ).join('') || '';
    return `<div class="run-card">
      <div class="run-header">
        <span class="run-label ${{cls}}">${{label}}</span>
        <span class="run-score ${{scoreClass}}">${{score}}</span>
      </div>
      ${{iframeHtml}}
      <div class="assertions-list">${{assertionsHtml}}</div>
    </div>`;
  }}).join('');

  pane.innerHTML = `
    <div class="prompt-box">
      <h3>Prompt</h3>
      <div class="prompt-text">${{escapeHtml(r.prompt)}}</div>
    </div>
    <div class="runs-grid">${{runsHtml}}</div>
    <div class="feedback-section">
      <h3>Ваш фидбек по eval "${{r.eval_name}}"</h3>
      <textarea id="feedback-${{idx}}" placeholder="Что работает хорошо? Что нужно улучшить?"
        oninput="feedback['${{r.eval_name}}'] = this.value">${{feedback[r.eval_name]||''}}</textarea>
    </div>
    <div class="nav-buttons">
      ${{idx > 0 ? `<button class="btn btn-secondary" onclick="navigate(-1)">← Предыдущий</button>` : ''}}
      ${{idx < REVIEWS.length-1 ? `<button class="btn btn-primary" onclick="navigate(1)">Следующий →</button>` : ''}}
    </div>
  `;
}}

function navigate(delta) {{
  const next = currentIdx + delta;
  if (next < 0 || next >= REVIEWS.length) return;
  const items = document.querySelectorAll('.eval-item');
  showEval(next, items[next]);
  items[next].scrollIntoView({{block: 'nearest'}});
}}

function escapeHtml(s) {{
  return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}}
function escapeAttr(s) {{
  return (s||'').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
}}

function submitAllFeedback() {{
  const reviews = REVIEWS.map(r => ({{
    run_id: r.eval_name + '-with_skill',
    feedback: feedback[r.eval_name] || '',
    timestamp: new Date().toISOString()
  }}));
  const blob = new Blob([JSON.stringify({{reviews, status: 'complete'}}, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'feedback.json';
  a.click();
  alert('Фидбек сохранён! Файл feedback.json скачан.');
}}

document.addEventListener('keydown', e => {{
  if (e.key === 'ArrowRight') navigate(1);
  if (e.key === 'ArrowLeft') navigate(-1);
}});

buildEvalList();
showEval(0, null);
</script>
</body>
</html>"""

def build_benchmark_html(benchmark_data):
    if not benchmark_data:
        return "<p style='color:#888;padding:24px'>Нет данных бенчмарка.</p>"

    rows = ""
    for config in benchmark_data.get("configurations", []):
        name = config["name"]
        mean_pass = config.get("mean_pass_rate", 0)
        pass_cls = "high" if mean_pass >= 0.9 else "med" if mean_pass >= 0.7 else "low"
        mean_tokens = config.get("mean_tokens", 0)
        mean_dur = config.get("mean_duration_ms", 0)
        rows += f"""<tr>
          <td><strong>{name}</strong></td>
          <td class="pass-rate {pass_cls}">{mean_pass*100:.0f}%</td>
          <td>{mean_tokens:,.0f}</td>
          <td>{mean_dur/1000:.1f}s</td>
        </tr>"""
        for ev in config.get("evals", []):
            ep = ev.get("pass_rate", 0)
            ep_cls = "high" if ep >= 0.9 else "med" if ep >= 0.7 else "low"
            rows += f"""<tr style="opacity:0.7">
              <td style="padding-left:30px">↳ {ev['eval_name']}</td>
              <td class="pass-rate {ep_cls}">{ep*100:.0f}%</td>
              <td>{ev.get('total_tokens',0):,.0f}</td>
              <td>{ev.get('duration_ms',0)/1000:.1f}s</td>
            </tr>"""

    delta = benchmark_data.get("delta_pass_rate", "")
    notes_html = ""
    for note in benchmark_data.get("analyst_notes", []):
        notes_html += f"<li>{note}</li>"

    return f"""
<h2 style="margin-bottom:20px;font-size:1.2rem">Benchmark Results</h2>
{f'<div style="background:rgba(0,212,170,0.1);border:1px solid #00d4aa;border-radius:8px;padding:12px 16px;margin-bottom:20px;font-size:0.9rem">Δ Pass rate vs baseline: <strong style="color:#00d4aa">{delta}</strong></div>' if delta else ''}
<table class="benchmark-table">
  <thead><tr><th>Configuration</th><th>Pass Rate</th><th>Avg Tokens</th><th>Avg Duration</th></tr></thead>
  <tbody>{rows}</tbody>
</table>
<div class="analyst-notes">
  <h3>Analyst Notes</h3>
  <ul>{notes_html}</ul>
</div>"""

def serve(html_content, port=8877):
    """Serve the HTML on a local port."""
    import tempfile
    tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8')
    tmp.write(html_content)
    tmp.close()

    class Handler(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            with open(tmp.name, 'rb') as f:
                self.wfile.write(f.read())
        def log_message(self, *args): pass

    # Find free port
    sock = socket.socket()
    sock.bind(('', 0))
    port = sock.getsockname()[1]
    sock.close()

    server = http.server.HTTPServer(('localhost', port), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    url = f"http://localhost:{port}"
    print(f"Eval viewer: {url}")
    webbrowser.open(url)
    return server, url

def main():
    parser = argparse.ArgumentParser(description="Generate eval review viewer")
    parser.add_argument("workspace", help="Path to iteration directory (e.g. iteration-1/)")
    parser.add_argument("--skill-name", default="skill", help="Skill name for display")
    parser.add_argument("--benchmark", help="Path to benchmark.json")
    parser.add_argument("--previous-workspace", help="Path to previous iteration directory")
    parser.add_argument("--static", help="Write static HTML to this path instead of serving")
    args = parser.parse_args()

    iteration_dir = Path(args.workspace)
    if not iteration_dir.exists():
        print(f"Error: {iteration_dir} does not exist")
        return

    print(f"Loading evals from {iteration_dir}...")
    reviews = build_review_data(iteration_dir, args.previous_workspace)
    print(f"Found {len(reviews)} evals")

    benchmark_data = None
    if args.benchmark:
        benchmark_data = read_json(args.benchmark)

    html = build_html(reviews, args.skill_name, benchmark_data, iteration_dir)

    if args.static:
        out = Path(args.static)
        out.write_text(html, encoding="utf-8")
        print(f"Static HTML written to: {out}")
        webbrowser.open(f"file://{out.absolute()}")
    else:
        server, url = serve(html)
        print(f"Server running at {url} — press Ctrl+C to stop")
        try:
            import time
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            server.shutdown()
            print("Server stopped")

if __name__ == "__main__":
    main()
