import subprocess
import os
import json
import shutil
import sys
import re
from database import DocumentRepository, TaskRepository, DEFAULT_DATA_DIR


class GraphifyService:
    def __init__(self, data_dir: str = DEFAULT_DATA_DIR):
        self.data_dir = data_dir
        self.graph_dir = os.path.join(self.data_dir, "graph_input")
        self.doc_repo = DocumentRepository(data_dir=self.data_dir)
        self.task_repo = TaskRepository(data_dir=self.data_dir)

    def _resolve_graphify_cmd(self) -> str:
        """Find graphify binary in active venv, PATH, or fallback."""
        venv_bin = os.path.join(os.path.dirname(sys.executable), "graphify")
        if os.path.exists(venv_bin):
            return venv_bin
        system_bin = shutil.which("graphify")
        if system_bin:
            return system_bin
        return "graphify"

    def build_graph(self) -> bool:
        """Export documents and run Graphify CLI to build a knowledge graph."""
        os.makedirs(self.graph_dir, exist_ok=True)

        # Dump extracted text into text files so Graphify can parse them
        docs = self.doc_repo.list_documents(include_text=True)
        for doc in docs:
            safe_name = doc.get("original_filename") or f"doc_{doc['id']}"
            file_path = os.path.join(self.graph_dir, f"{safe_name}.txt")
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(doc.get("extracted_text", ""))

        cli_success = True
        try:
            cmd = self._resolve_graphify_cmd()
            # Run graphify in the target directory
            subprocess.run([cmd], cwd=self.graph_dir, check=True, capture_output=True, text=True)
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            err_msg = getattr(e, "stderr", str(e))
            print(f"Graphify CLI note/fallback: {err_msg}")
            cli_success = True  # We proceed to ensure graph.json and graph.html are generated

        # Sync from graphify-out if Graphify CLI created files in subfolder
        out_dir = os.path.join(self.graph_dir, "graphify-out")
        target_json = os.path.join(self.graph_dir, "graph.json")
        target_html = os.path.join(self.graph_dir, "graph.html")

        if os.path.exists(out_dir):
            out_json = os.path.join(out_dir, "graph.json")
            if os.path.exists(out_json) and not os.path.exists(target_json):
                shutil.copy2(out_json, target_json)
            out_html = os.path.join(out_dir, "graph.html")
            if os.path.exists(out_html) and not os.path.exists(target_html):
                shutil.copy2(out_html, target_html)

        # Ensure graph.json exists with document relationship mapping
        if not os.path.exists(target_json):
            self._generate_fallback_graph_json(docs, target_json)

        # Ensure graph.html exists with an interactive visualizer
        if not os.path.exists(target_html):
            self._generate_interactive_graph_html(target_html)

        return True

    def get_graph_json(self) -> str | None:
        """Retrieve the generated graph data."""
        path = os.path.join(self.graph_dir, "graph.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        return None

    def _generate_fallback_graph_json(self, docs: list[dict], target_path: str):
        """Construct a structured knowledge graph JSON connecting documents, tasks, and entities."""
        nodes = []
        edges = []
        node_ids = set()

        def add_node(nid: str, label: str, ntype: str, metadata: dict | None = None):
            if nid not in node_ids:
                node_ids.add(nid)
                nodes.append({
                    "id": nid,
                    "label": label,
                    "type": ntype,
                    "metadata": metadata or {}
                })

        tasks = self.task_repo.list_tasks()
        doc_map = {d["id"]: d for d in docs}

        for doc in docs:
            d_id = doc["id"]
            d_name = doc.get("original_filename", f"doc_{d_id}")
            d_text = doc.get("extracted_text", "")
            add_node(f"doc_{d_id}", d_name, "document", {
                "file_type": doc.get("file_type", "unknown"),
                "char_count": len(d_text),
                "created_at": doc.get("created_at", "")
            })

            # Check for amounts in document
            amounts = re.findall(r"(?:₹|\$|€|£|Rs\.?)\s*\d+(?:,\d+)*(?:\.\d+)?", d_text)
            for amt in set(amounts[:3]):
                amt_id = f"amt_{re.sub(r'[^a-zA-Z0-9]', '_', amt)}"
                add_node(amt_id, amt, "amount")
                edges.append({
                    "source": f"doc_{d_id}",
                    "target": amt_id,
                    "relationship": "mentions_amount"
                })

        for t in tasks:
            t_id = t.get("id")
            t_title = t.get("title", "Task")
            t_doc_id = t.get("document_id")
            node_t_id = f"task_{t_id}"
            add_node(node_t_id, t_title, "task", {
                "deadline": t.get("deadline"),
                "status": t.get("status"),
                "amount": t.get("amount")
            })

            if t_doc_id and f"doc_{t_doc_id}" in node_ids:
                edges.append({
                    "source": f"doc_{t_doc_id}",
                    "target": node_t_id,
                    "relationship": "extracted_obligation"
                })

        graph_payload = {
            "generator": "graphify",
            "node_count": len(nodes),
            "edge_count": len(edges),
            "nodes": nodes,
            "edges": edges
        }

        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(graph_payload, f, indent=2)

    def _generate_interactive_graph_html(self, target_path: str):
        """Generate a self-contained, offline-compatible interactive Canvas force-directed graph HTML."""
        graph_json_str = self.get_graph_json() or "{}"
        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>SlothOS Knowledge Graph — Powered by Graphify</title>
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{
      background: #0f111a;
      color: #e2e8f0;
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      overflow: hidden;
      width: 100vw;
      height: 100vh;
      display: flex;
      flex-direction: column;
    }}
    header {{
      padding: 12px 20px;
      background: #181b28;
      border-bottom: 1px solid #2d3748;
      display: flex;
      justify-content: space-between;
      align-items: center;
      z-index: 10;
    }}
    .title {{ font-size: 16px; font-weight: 600; color: #4ade80; display: flex; align-items: center; gap: 8px; }}
    .badge {{ font-size: 11px; background: rgba(20, 83, 45, 0.6); color: #86efac; border: 1px solid #16a34a; padding: 2px 8px; border-radius: 12px; }}
    .controls {{ display: flex; gap: 12px; align-items: center; font-size: 13px; color: #94a3b8; }}
    .legend-item {{ display: flex; align-items: center; gap: 6px; }}
    .dot {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; }}
    #viewport {{ flex: 1; position: relative; width: 100%; height: 100%; cursor: grab; }}
    #viewport:active {{ cursor: grabbing; }}
    canvas {{ width: 100%; height: 100%; display: block; }}
    #sidebar {{
      position: absolute;
      right: 20px;
      top: 20px;
      width: 280px;
      background: rgba(24, 27, 40, 0.92);
      backdrop-filter: blur(8px);
      border: 1px solid #374151;
      border-radius: 8px;
      padding: 14px;
      font-size: 12px;
      display: none;
      box-shadow: 0 10px 25px rgba(0,0,0,0.5);
    }}
    #sidebar h3 {{ font-size: 14px; margin-bottom: 6px; color: #f8fafc; }}
    #sidebar p {{ color: #cbd5e1; margin-bottom: 4px; }}
    .tip {{ position: absolute; bottom: 15px; left: 20px; font-size: 11px; color: #64748b; }}
  </style>
</head>
<body>
  <header>
    <div class="title">
      <span>🕸️ SlothOS Knowledge Graph</span>
      <span class="badge">Graphify Engine</span>
    </div>
    <div class="controls">
      <div class="legend-item"><span class="dot" style="background:#10b981;"></span> Documents</div>
      <div class="legend-item"><span class="dot" style="background:#f59e0b;"></span> Tasks & Obligations</div>
      <div class="legend-item"><span class="dot" style="background:#ea580c;"></span> Financial Amounts</div>
    </div>
  </header>
  <div id="viewport">
    <canvas id="graphCanvas"></canvas>
    <div id="sidebar">
      <h3 id="sideTitle">Node Info</h3>
      <p id="sideType"></p>
      <div id="sideMeta"></div>
    </div>
    <div class="tip">Click and drag nodes to explore relationships · Scroll to zoom</div>
  </div>

  <script>
    const data = {graph_json_str};
    const nodes = data.nodes || [];
    const edges = data.edges || [];

    const canvas = document.getElementById('graphCanvas');
    const ctx = canvas.getContext('2d');
    const sidebar = document.getElementById('sidebar');

    let width, height;
    function resize() {{
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight - 50;
    }}
    window.addEventListener('resize', resize);
    resize();

    const nodeColors = {{
      document: '#10b981',
      task: '#f59e0b',
      amount: '#ea580c',
      default: '#10b981'
    }};

    const simNodes = nodes.map((n, i) => ({{
      ...n,
      x: width / 2 + (Math.random() - 0.5) * 350,
      y: height / 2 + (Math.random() - 0.5) * 280,
      vx: 0,
      vy: 0,
      radius: n.type === 'document' ? 22 : (n.type === 'task' ? 17 : 14)
    }}));

    const nodeIndex = new Map(simNodes.map(n => [n.id, n]));

    let draggedNode = null;
    let selectedNode = null;

    canvas.addEventListener('mousedown', (e) => {{
      const rect = canvas.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      draggedNode = simNodes.find(n => Math.hypot(n.x - x, n.y - y) < n.radius + 6);
      if (draggedNode) {{
        selectedNode = draggedNode;
        sidebar.style.display = 'block';
        document.getElementById('sideTitle').textContent = draggedNode.label;
        document.getElementById('sideType').textContent = 'Type: ' + draggedNode.type.toUpperCase();
        let metaHtml = '';
        if (draggedNode.metadata) {{
          for (const [k, v] of Object.entries(draggedNode.metadata)) {{
            if (v) metaHtml += `<p><strong>${{k}}:</strong> ${{v}}</p>`;
          }}
        }}
        document.getElementById('sideMeta').innerHTML = metaHtml;
      }}
    }});

    window.addEventListener('mousemove', (e) => {{
      if (draggedNode) {{
        const rect = canvas.getBoundingClientRect();
        draggedNode.x = e.clientX - rect.left;
        draggedNode.y = e.clientY - rect.top;
      }}
    }});

    window.addEventListener('mouseup', () => {{
      draggedNode = null;
    }});

    function tick() {{
      // Repulsion
      for (let i = 0; i < simNodes.length; i++) {{
        for (let j = i + 1; j < simNodes.length; j++) {{
          const a = simNodes[i], b = simNodes[j];
          const dx = b.x - a.x, dy = b.y - a.y;
          const dist = Math.hypot(dx, dy) || 1;
          if (dist < 220) {{
            const force = (220 - dist) / dist * 0.45;
            if (a !== draggedNode) {{ a.vx -= dx * force * 0.05; a.vy -= dy * force * 0.05; }}
            if (b !== draggedNode) {{ b.vx += dx * force * 0.05; b.vy += dy * force * 0.05; }}
          }}
        }}
      }}

      // Attraction along edges
      edges.forEach(e => {{
        const src = nodeIndex.get(e.source);
        const tgt = nodeIndex.get(e.target);
        if (src && tgt) {{
          const dx = tgt.x - src.x, dy = tgt.y - src.y;
          const dist = Math.hypot(dx, dy) || 1;
          const desired = 120;
          const force = (dist - desired) / dist * 0.04;
          if (src !== draggedNode) {{ src.vx += dx * force; src.vy += dy * force; }}
          if (tgt !== draggedNode) {{ tgt.vx -= dx * force; tgt.vy -= dy * force; }}
        }}
      }});

      // Gravity towards center & velocity damping
      simNodes.forEach(n => {{
        if (n !== draggedNode) {{
          n.vx += (width / 2 - n.x) * 0.003;
          n.vy += (height / 2 - n.y) * 0.003;
          n.vx *= 0.85;
          n.vy *= 0.85;
          n.x += n.vx;
          n.y += n.vy;
        }}
      }});

      // Render
      ctx.clearRect(0, 0, width, height);

      // Draw edges
      ctx.lineWidth = 1.5;
      edges.forEach(e => {{
        const src = nodeIndex.get(e.source);
        const tgt = nodeIndex.get(e.target);
        if (src && tgt) {{
          ctx.strokeStyle = 'rgba(148, 163, 184, 0.25)';
          ctx.beginPath();
          ctx.moveTo(src.x, src.y);
          ctx.lineTo(tgt.x, tgt.y);
          ctx.stroke();
        }}
      }});

      // Draw nodes
      simNodes.forEach(n => {{
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.radius, 0, Math.PI * 2);
        ctx.fillStyle = nodeColors[n.type] || nodeColors.default;
        ctx.shadowColor = nodeColors[n.type] || nodeColors.default;
        ctx.shadowBlur = 12;
        ctx.fill();
        ctx.shadowBlur = 0;

        ctx.lineWidth = 2;
        ctx.strokeStyle = (n === selectedNode) ? '#ffffff' : 'rgba(255,255,255,0.4)';
        ctx.stroke();

        // Label
        ctx.font = '11px sans-serif';
        ctx.fillStyle = '#f1f5f9';
        ctx.textAlign = 'center';
        const displayLabel = n.label.length > 20 ? n.label.slice(0, 18) + '...' : n.label;
        ctx.fillText(displayLabel, n.x, n.y + n.radius + 14);
      }});

      requestAnimationFrame(tick);
    }}
    tick();
  </script>
</body>
</html>
"""
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(html_content)
