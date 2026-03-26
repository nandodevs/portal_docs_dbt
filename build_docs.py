import os
import shutil
import json
import time

try:
    import markdown
    MARKDOWN_AVAILABLE = True
except ImportError:
    MARKDOWN_AVAILABLE = False
    print("⚠️  Lib 'markdown' não instalada. Execute: pip install markdown")
    print("   O README será exibido como texto simples como fallback.")

# ── CONFIGURAÇÕES ─────────────────────────────────────────────
SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
DBT_ROOT_DIR = os.path.join(os.path.dirname(SCRIPT_DIR), 'dbt')
STATIC_DIR   = os.path.join(SCRIPT_DIR, 'static')

EDR_OUTPUT_DIR = "edr_target"
EDR_HTML_NAME  = "elementary_output.html"
EDR_JSON_NAME  = "elementary_output.json"


# ── 1. DESCOBERTA DE PROJETOS ─────────────────────────────────
def discover_projects() -> dict:
    """Varre DBT_ROOT_DIR e retorna {folder_name: url_slug}."""
    projects = {}
    if not os.path.exists(DBT_ROOT_DIR):
        print(f"❌ Diretório não encontrado: {DBT_ROOT_DIR}")
        return projects

    print(f"🔍 Procurando projetos em: {DBT_ROOT_DIR}")
    for item in sorted(os.listdir(DBT_ROOT_DIR)):
        project_path = os.path.join(DBT_ROOT_DIR, item)
        dbt_yml      = os.path.join(project_path, 'dbt_project.yml')
        if os.path.isdir(project_path) and os.path.exists(dbt_yml):
            slug = item.replace("projeto_", "").replace("dbt_", "")
            projects[item] = slug
            print(f"   📁 {item}  →  slug: {slug}")

    return projects


# ── 2. LEITURA E CONVERSÃO DO README ─────────────────────────
def read_readme(project_path: str, label: str) -> str:
    """
    Lê o README.md do projeto dbt e retorna HTML renderizado.
    Fallback para texto simples se a lib markdown não estiver instalada.
    """
    readme_path = None
    for name in ["README.md", "readme.md", "Readme.md", "README"]:
        candidate = os.path.join(project_path, name)
        if os.path.exists(candidate):
            readme_path = candidate
            break

    if not readme_path:
        print(f"   ⚠️  README não encontrado em: {project_path}")
        return "<p class='readme-empty'>README.md não encontrado para este projeto.</p>"

    try:
        with open(readme_path, "r", encoding="utf-8") as f:
            content = f.read()

        if MARKDOWN_AVAILABLE:
            html = markdown.markdown(
                content,
                extensions=["tables", "fenced_code", "toc", "nl2br"]
            )
            print(f"   📖 README renderizado: {os.path.basename(readme_path)} ({len(content)} chars)")
            return html
        else:
            escaped = content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            return f"<pre class='readme-pre'>{escaped}</pre>"

    except Exception as e:
        print(f"   ❌ Erro ao ler README de {label}: {e}")
        return f"<p class='readme-error'>Erro ao carregar README: {e}</p>"


# ── 3. CÓPIA DOS ARQUIVOS DO ELEMENTARY ───────────────────────
def copy_edr_files(project_folder: str, project_path: str,
                   dest_path: str) -> bool:
    """
    Copia HTML e JSON de edr_target/ para a pasta do portal.
    Retorna True se o JSON foi copiado com sucesso.
    """
    edr_dir  = os.path.join(project_path, EDR_OUTPUT_DIR)
    src_html = os.path.join(edr_dir, EDR_HTML_NAME)
    src_json = os.path.join(edr_dir, EDR_JSON_NAME)
    dst_html = os.path.join(dest_path, 'elementary_report.html')
    dst_json = os.path.join(dest_path, EDR_JSON_NAME)

    # HTML
    if os.path.exists(src_html):
        shutil.copy2(src_html, dst_html)
        inject_home_button(dst_html)
        print(f"   📄 HTML copiado e botão home injetado.")
    else:
        print(f"   ⚠️  HTML não encontrado: {src_html}")
        print(f"        Verifique se o edr report foi executado na DAG.")

    # JSON
    if os.path.exists(src_json):
        shutil.copy2(src_json, dst_json)
        print(f"   📄 JSON copiado.")
        return True

    print(f"   ⚠️  JSON não encontrado: {src_json}")
    print(f"        O card será exibido sem métricas.")
    return False


# ── 3. LEITURA DAS MÉTRICAS DO JSON ──────────────────────────
def read_json_metrics(json_path: str, label: str) -> dict:
    """
    Lê o JSON do Elementary e retorna métricas consolidadas.

    Estrutura do JSON (Elementary >= 1.x):
      data["test_results_totals"] → {model_id: {errors, warnings, passed, failures}}
      data["creation_time"]       → str ISO timestamp
    """
    default = {"tests": 0, "failed": 0, "warnings": 0,
               "errors": 0, "last_update": "-", "status": "warning"}

    if not os.path.exists(json_path):
        return default

    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, dict):
            print(f"   ⚠️  JSON de {label} com formato inesperado: {type(data)}")
            return default

        total_passed   = 0
        total_failures = 0
        total_warnings = 0
        total_errors   = 0

        for model_totals in data.get("test_results_totals", {}).values():
            if not isinstance(model_totals, dict):
                continue
            total_passed   += model_totals.get("passed",   0)
            total_failures += model_totals.get("failures", 0)
            total_warnings += model_totals.get("warnings", 0)
            total_errors   += model_totals.get("errors",   0)

        total_tests = total_passed + total_failures + total_warnings + total_errors
        last_update = (data.get("creation_time") or "-")[:10]

        if total_errors > 0 or total_failures > 0:
            status = "error"
        elif total_warnings > 0:
            status = "warning"
        elif total_tests > 0:
            status = "healthy"
        else:
            status = "warning"

        metrics = {
            "tests":       total_tests,
            "failed":      total_failures,
            "warnings":    total_warnings,
            "errors":      total_errors,
            "last_update": last_update,
            "status":      status,
        }

        print(f"   📊 {label}: {total_tests} testes | "
              f"✅ {total_passed} ok | ❌ {total_failures} falhas | "
              f"⚠️  {total_warnings} warnings | 🔴 {total_errors} errors")
        return metrics

    except Exception as e:
        print(f"   ⚠️  Erro ao ler JSON de {label}: {e}")
        return default


# ── 4. INJEÇÃO DO BOTÃO HOME ──────────────────────────────────
def inject_home_button(html_path: str) -> bool:
    home_btn = """
    <style>
      .dbt-home-btn {
        position:fixed; bottom:20px; right:20px; z-index:99999;
        background:#0B5D38; color:white; padding:12px 24px;
        border-radius:30px; text-decoration:none; font-weight:bold;
        font-family:sans-serif; box-shadow:0 4px 10px rgba(0,0,0,.3);
        border:2px solid white; transition:all .2s ease;
      }
      .dbt-home-btn:hover { background:#1A7F4A; transform:translateY(-2px); }
    </style>
    <a href="/" class="dbt-home-btn">🏠 Voltar ao Hub</a>
    """
    try:
        with open(html_path, 'r', encoding='utf-8') as f:
            content = f.read()
        if '</body>' in content:
            with open(html_path, 'w', encoding='utf-8') as f:
                f.write(content.replace('</body>', home_btn + '</body>'))
            return True
    except Exception as e:
        print(f"   ❌ Erro ao injetar botão home: {e}")
    return False


# ── 5. GERAÇÃO DO INDEX.HTML ──────────────────────────────────
def generate_index_html(projects_metrics: dict):
    """Gera o portal index.html com cards e drawer lateral por projeto."""
    cache_buster = int(time.time())
    cards_html   = ""
    drawers_html = ""

    for folder, info in sorted(projects_metrics.items()):
        slug    = info["slug"]
        metrics = info["metrics"]
        readme  = info.get("readme", "<p>README não disponível.</p>")
        title   = slug.replace("_", " ").title()

        if "projeto1" in slug:
            icon, tag = "📈", "Vendas"
        elif "projeto2" in slug:
            icon, tag = "📅", "Calendário"
        else:
            icon, tag = "📊", "Dados"

        passed = metrics["tests"] - metrics["failed"] - metrics["warnings"] - metrics["errors"]
        passed = max(passed, 0)
        passed_pct = round(passed / metrics["tests"] * 100) if metrics["tests"] > 0 else 0

        # Card
        cards_html += f"""
        <div class="project-card" data-tag="{tag}" data-title="{title}"
             onclick="openDrawer('{slug}')">
          <div class="favorite" onclick="event.stopPropagation();toggleFavorite(this)">⭐</div>
          <div class="icon">{icon}</div>
          <div class="card-header">
            <span class="tag">{tag}</span>
            <span class="status {metrics['status']}" title="{metrics['status']}"></span>
          </div>
          <h2>{title}</h2>
          <p class="desc">Projeto: <strong>{folder}</strong></p>
          <div class="metrics">
            <div><span class="metric-number">{metrics['tests']}</span>
                 <span class="metric-label">testes</span></div>
            <div><span class="metric-number error-num">{metrics['failed']}</span>
                 <span class="metric-label">falhas</span></div>
            <div><span class="metric-number warn-num">{metrics['warnings']}</span>
                 <span class="metric-label">warnings</span></div>
            <div><span class="metric-number">{metrics['last_update']}</span>
                 <span class="metric-label">update</span></div>
          </div>
          <button class="card-btn">Ver detalhes →</button>
        </div>"""

        # Drawer individual por projeto (oculto no HTML, aberto via JS)
        drawers_html += f"""
        <div class="drawer" id="drawer-{slug}">
          <div class="drawer-header">
            <div class="drawer-header-top">
              <span class="drawer-icon">{icon}</span>
              <span class="drawer-title">{title}</span>
              <span class="drawer-badge">{tag}</span>
              <button class="drawer-close" onclick="closeDrawer()">✕</button>
            </div>
            <div class="drawer-meta">
              {folder} &nbsp;•&nbsp; atualizado em {metrics['last_update']}
              &nbsp;•&nbsp;
              <span class="drawer-status-pill {metrics['status']}">{metrics['status']}</span>
            </div>
          </div>
          <div class="drawer-body">
            <div class="drawer-section">
              <div class="section-label">Resumo de qualidade</div>
              <div class="quality-grid">
                <div class="q-card"><span class="q-num">{metrics['tests']}</span><span class="q-lbl">testes</span></div>
                <div class="q-card"><span class="q-num ok">{passed}</span><span class="q-lbl">passando</span></div>
                <div class="q-card"><span class="q-num red">{metrics['failed']}</span><span class="q-lbl">falhas</span></div>
                <div class="q-card"><span class="q-num orange">{metrics['warnings']}</span><span class="q-lbl">warnings</span></div>
              </div>
              <div class="progress-wrap">
                <div class="progress-label">
                  <span>Testes passando</span><span>{passed_pct}%</span>
                </div>
                <div class="progress-bar">
                  <div class="progress-fill {'red' if metrics['failed'] > 0 else ''}"
                       style="width:{passed_pct}%"></div>
                </div>
              </div>
            </div>
            <div class="drawer-section readme-section">
              <div class="section-label">Documentação do projeto</div>
              <div class="readme-content">{readme}</div>
            </div>
          </div>
          <div class="drawer-footer">
            <a href="/static/{slug}/elementary_report.html?v={cache_buster}"
               class="report-btn" target="_blank">
              Ver relatório →
            </a>
          </div>
        </div>"""

    html_content = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate"/>
<meta http-equiv="Pragma" content="no-cache"/>
<meta http-equiv="Expires" content="0"/>
<title>Portal de Documentação – Maxi Dados</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  body {{
    font-family: system-ui, sans-serif;
    background: linear-gradient(135deg, #0B5D38, #1A7F4A);
    color: white; min-height: 100vh; margin: 0;
    display: flex; flex-direction: column;
  }}
  /* ── Layout ── */
  .portal-wrap {{ flex: 1; padding: 40px 40px 24px; display: flex; flex-direction: column; }}
  header {{ text-align: center; margin-bottom: 28px; }}
  header h1 {{ margin: 0 0 6px; font-size: 2rem; }}
  header p  {{ margin: 0; opacity: .8; font-size: .95rem; }}
  .top-bar  {{ display:flex; gap:12px; flex-wrap:wrap; margin-bottom:28px; align-items:center; }}
  .search   {{ flex:1; min-width:200px; padding:10px 16px; border-radius:8px; border:none; font-size:1rem; }}
  .filters  {{ display:flex; gap:8px; flex-wrap:wrap; }}
  .filters button {{
    padding:8px 18px; border-radius:20px; border:2px solid white;
    background:transparent; color:white; cursor:pointer; font-weight:bold; transition:all .2s;
  }}
  .filters button:hover, .filters button.active {{ background:rgba(255,255,255,.2); }}
  .projects-grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(290px,1fr)); gap:20px; }}
  footer {{
    text-align:center; padding: 16px 40px;
    font-size:.82rem; color:rgba(255,255,255,.5);
    background:rgba(0,0,0,.15);
    position: sticky; bottom: 0;
  }}
  /* ── Cards ── */
  .project-card {{
    background:#E6F4EC; color:#2F4F42; border-radius:12px; padding:20px;
    position:relative; display:flex; flex-direction:column; gap:10px; cursor:pointer;
    transition:transform .25s, box-shadow .25s;
    box-shadow:0 4px 6px rgba(0,0,0,.1); animation:fadeUp .4s ease;
  }}
  .project-card:hover {{ transform:translateY(-5px); box-shadow:0 12px 24px rgba(0,0,0,.2); }}
  @keyframes fadeUp {{ from {{ opacity:0; transform:translateY(16px); }} to {{ opacity:1; transform:none; }} }}
  .favorite {{ position:absolute; top:12px; right:12px; cursor:pointer; font-size:1.2rem; user-select:none; }}
  .icon {{ font-size:2rem; }}
  .card-header {{ display:flex; align-items:center; gap:8px; }}
  .tag {{ background:#0B5D38; color:white; border-radius:12px; padding:2px 10px; font-size:.78rem; font-weight:bold; }}
  .status {{ width:11px; height:11px; border-radius:50%; margin-left:auto; flex-shrink:0; }}
  .status.healthy {{ background:#2ECC71; box-shadow:0 0 6px #2ECC71; }}
  .status.error   {{ background:#E74C3C; box-shadow:0 0 6px #E74C3C; }}
  .status.warning {{ background:#F1C40F; box-shadow:0 0 6px #F1C40F; }}
  h2 {{ margin:0; font-size:1.05rem; }}
  .desc {{ margin:0; font-size:.82rem; opacity:.7; }}
  .metrics {{ display:flex; gap:12px; flex-wrap:wrap; }}
  .metrics div {{ display:flex; flex-direction:column; align-items:center; min-width:48px; }}
  .metric-number {{ font-size:1.15rem; font-weight:bold; }}
  .metric-number.error-num {{ color:#C0392B; }}
  .metric-number.warn-num  {{ color:#D35400; }}
  .metric-label {{ font-size:.72rem; opacity:.65; }}
  .card-btn {{
    background:#0B5D38; color:white; border:none; border-radius:8px;
    padding:10px; font-size:.9rem; font-weight:bold; cursor:pointer;
    margin-top:auto; transition:background .2s; width:100%;
  }}
  .card-btn:hover {{ background:#1A7F4A; }}
  /* ── Overlay ── */
  .overlay {{
    display:none; position:fixed; inset:0; background:rgba(0,0,0,.45); z-index:100;
  }}
  .overlay.open {{ display:flex; justify-content:flex-end; }}
  /* ── Drawer ── */
  .drawer {{
    display:none; width:min(680px, 90vw); height:100%;
    background:#fff; flex-direction:column;
    transform:translateX(100%); transition:transform .25s ease; overflow:hidden;
  }}
  .overlay.open .drawer.active {{
    display:flex; transform:translateX(0);
  }}
  .drawer-header {{
    background:#0B5D38; padding:18px 20px 14px; flex-shrink:0;
  }}
  .drawer-header-top {{ display:flex; align-items:center; gap:10px; margin-bottom:6px; }}
  .drawer-icon  {{ font-size:1.5rem; }}
  .drawer-title {{ font-size:1.1rem; font-weight:600; color:#fff; }}
  .drawer-badge {{
    font-size:.75rem; padding:2px 10px; border-radius:10px;
    background:rgba(255,255,255,.2); color:#fff; font-weight:500;
  }}
  .drawer-close {{
    margin-left:auto; background:rgba(255,255,255,.15); border:none; color:#fff;
    width:28px; height:28px; border-radius:50%; cursor:pointer; font-size:1rem;
    display:flex; align-items:center; justify-content:center;
  }}
  .drawer-close:hover {{ background:rgba(255,255,255,.3); }}
  .drawer-meta {{ font-size:.78rem; color:rgba(255,255,255,.7); }}
  .drawer-status-pill {{
    display:inline-block; padding:1px 8px; border-radius:8px; font-weight:600; font-size:.72rem;
  }}
  .drawer-status-pill.healthy {{ background:#2ECC71; color:#0a4a1a; }}
  .drawer-status-pill.error   {{ background:#E74C3C; color:#fff; }}
  .drawer-status-pill.warning {{ background:#F1C40F; color:#5a3d00; }}
  .drawer-body {{ flex:1; overflow-y:auto; padding:20px; display:flex; flex-direction:column; gap:20px; }}
  .drawer-section {{ display:flex; flex-direction:column; gap:10px; }}
  .section-label {{
    font-size:.72rem; font-weight:700; color:#888;
    text-transform:uppercase; letter-spacing:.06em;
  }}
  /* ── Quality grid ── */
  .quality-grid {{ display:grid; grid-template-columns:repeat(4,1fr); gap:10px; }}
  .q-card {{
    background:#f5f5f3; border-radius:8px; padding:10px 8px;
    display:flex; flex-direction:column; align-items:center; gap:3px;
  }}
  .q-num {{ font-size:1.4rem; font-weight:600; color:#2F4F42; }}
  .q-num.ok     {{ color:#27ae60; }}
  .q-num.red    {{ color:#C0392B; }}
  .q-num.orange {{ color:#D35400; }}
  .q-lbl {{ font-size:.72rem; color:#888; }}
  .progress-wrap {{ margin-top:4px; }}
  .progress-label {{ display:flex; justify-content:space-between; font-size:.78rem; color:#888; margin-bottom:4px; }}
  .progress-bar {{ height:6px; border-radius:3px; background:#e0e0e0; overflow:hidden; }}
  .progress-fill {{ height:100%; border-radius:3px; background:#2ECC71; transition:width .4s; }}
  .progress-fill.red {{ background:#E74C3C; }}
  /* ── README ── */
  .readme-section {{ flex:1; }}
  .readme-content {{
    font-size:.88rem; color:#333; line-height:1.7;
    border:1px solid #e8e8e8; border-radius:8px; padding:16px 20px;
    background:#fafaf8; overflow-y:auto; max-height:55vh;
  }}
  .readme-content h1 {{ font-size:1.2rem; font-weight:600; color:#1a3a2a; margin:0 0 12px; padding-bottom:8px; border-bottom:1px solid #e0e0e0; }}
  .readme-content h2 {{ font-size:1rem; font-weight:600; color:#1a3a2a; margin:16px 0 8px; }}
  .readme-content h3 {{ font-size:.92rem; font-weight:600; color:#2a4a3a; margin:12px 0 6px; }}
  .readme-content p  {{ margin:0 0 10px; }}
  .readme-content ul, .readme-content ol {{ padding-left:20px; margin:0 0 10px; }}
  .readme-content li {{ margin-bottom:4px; }}
  .readme-content code {{
    background:#eef2ee; padding:1px 5px; border-radius:3px;
    font-family:monospace; font-size:.82rem; color:#1a3a2a;
  }}
  .readme-content pre {{
    background:#1e2d1e; color:#c8e6c9; padding:12px 14px;
    border-radius:6px; overflow-x:auto; font-size:.8rem; margin:10px 0;
  }}
  .readme-content pre code {{ background:none; color:inherit; padding:0; }}
  .readme-content table {{ border-collapse:collapse; width:100%; margin:10px 0; font-size:.82rem; }}
  .readme-content th {{ background:#e8f0e8; padding:6px 10px; text-align:left; border:1px solid #d0dcd0; }}
  .readme-content td {{ padding:5px 10px; border:1px solid #e0e8e0; }}
  .readme-content tr:nth-child(even) td {{ background:#f4f8f4; }}
  .readme-content a {{ color:#0B5D38; }}
  .readme-empty, .readme-error {{ color:#888; font-style:italic; }}
  .readme-pre {{ white-space:pre-wrap; font-size:.82rem; }}
  /* ── Drawer footer ── */
  .drawer-footer {{
    padding:14px 20px; border-top:1px solid #e8e8e8; flex-shrink:0; background:#fff;
  }}
  .report-btn {{
    display:block; text-align:center; background:#0B5D38; color:#fff;
    padding:12px; border-radius:8px; text-decoration:none; font-weight:bold;
    font-size:.92rem; transition:background .2s;
  }}
  .report-btn:hover {{ background:#1A7F4A; }}
</style>
</head>
<body>
<div class="portal-wrap">
  <header>
    <h1>🌿 Portal de Documentação – Maxi Dados</h1>
    <p>Monitoramento de pipelines, qualidade e documentação DBT</p>
  </header>
  <div class="top-bar">
    <input type="text" id="search" placeholder="Buscar projeto..." class="search" oninput="buscar()"/>
    <div class="filters">
      <button onclick="filtrar('all',this)" class="active">Todos</button>
      <button onclick="filtrar('Vendas',this)">Vendas</button>
      <button onclick="filtrar('Datas',this)">Datas</button>
      <button onclick="filtrar('Dados',this)">Dados</button>
    </div>
  </div>
  <div class="projects-grid" id="grid">{cards_html}</div>
</div>

<footer>© 2026 MaxiDados • DataOps Portal</footer>

<div class="overlay" id="overlay" onclick="closeOnBg(event)">
  {drawers_html}
</div>

<script>
  let tagAtiva = 'all';

  function buscar() {{
    const q = document.getElementById('search').value.toLowerCase();
    document.querySelectorAll('.project-card').forEach(c => {{
      c.style.display = (c.innerText.toLowerCase().includes(q) &&
        (tagAtiva === 'all' || c.dataset.tag === tagAtiva)) ? 'flex' : 'none';
    }});
  }}

  function filtrar(tag, btn) {{
    tagAtiva = tag;
    document.querySelectorAll('.filters button').forEach(b => b.classList.remove('active'));
    if (btn) btn.classList.add('active');
    buscar();
  }}

  function openDrawer(slug) {{
    document.querySelectorAll('.drawer').forEach(d => d.classList.remove('active'));
    const drawer = document.getElementById('drawer-' + slug);
    if (drawer) {{
      drawer.classList.add('active');
      document.getElementById('overlay').classList.add('open');
    }}
  }}

  function closeDrawer() {{
    document.getElementById('overlay').classList.remove('open');
    document.querySelectorAll('.drawer').forEach(d => d.classList.remove('active'));
  }}

  function closeOnBg(e) {{
    if (e.target === document.getElementById('overlay')) closeDrawer();
  }}

  document.addEventListener('keydown', e => {{ if (e.key === 'Escape') closeDrawer(); }});

  function toggleFavorite(el) {{
    const id = el.closest('.project-card').dataset.title;
    let favs = JSON.parse(localStorage.getItem('favorites') || '[]');
    if (favs.includes(id)) {{ favs = favs.filter(x => x !== id); el.innerText = '⭐'; }}
    else {{ favs.push(id); el.innerText = '🌟'; }}
    localStorage.setItem('favorites', JSON.stringify(favs));
  }}

  window.onload = () => {{
    const favs = JSON.parse(localStorage.getItem('favorites') || '[]');
    document.querySelectorAll('.project-card').forEach(c => {{
      if (favs.includes(c.dataset.title)) c.querySelector('.favorite').innerText = '🌟';
    }});
  }};
</script>
</body>
</html>"""

    index_path = os.path.join(SCRIPT_DIR, "index.html")
    with open(index_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"✅ index.html gerado: {index_path}")


# ── 6. ORQUESTRADOR ───────────────────────────────────────────
def build_and_copy():
    print(f"📂 DBT_ROOT_DIR : {DBT_ROOT_DIR}")
    print(f"📂 STATIC_DIR   : {STATIC_DIR}")

    projects = discover_projects()
    if not projects:
        print("❌ Nenhum projeto encontrado.")
        return

    projects_metrics = {}

    for project_folder, url_name in projects.items():
        print(f"\n{'─'*52}")
        print(f"🚀 {project_folder}  (slug: {url_name})")

        project_path = os.path.join(DBT_ROOT_DIR, project_folder)
        dest_path    = os.path.join(STATIC_DIR, url_name)

        if not os.path.exists(project_path):
            print(f"❌ Pasta não encontrada: {project_path}")
            continue

        if os.path.exists(dest_path):
            try:
                shutil.rmtree(dest_path)
            except PermissionError as e:
                print(f"   ⚠️  Não foi possível limpar {dest_path}: {e}")
        os.makedirs(dest_path, exist_ok=True)

        copy_edr_files(project_folder, project_path, dest_path)

        dst_json = os.path.join(dest_path, EDR_JSON_NAME)
        metrics  = read_json_metrics(dst_json, url_name)
        readme   = read_readme(project_path, url_name)

        projects_metrics[project_folder] = {
            "slug":    url_name,
            "metrics": metrics,
            "readme":  readme,
        }

    print(f"\n{'─'*52}")
    generate_index_html(projects_metrics)
    print("\n✅ Portal atualizado com sucesso!")


if __name__ == "__main__":
    build_and_copy()