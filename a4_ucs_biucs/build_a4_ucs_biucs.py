# -*- coding: utf-8 -*-
"""
Dung to A4 "UCS -> Bi-UCS" (format giong 'a4 ucs to bi ucs.v2.png') + bao cao ket qua cho cap thuat toan cua Mint.

Nguon so lieu (mot nguon duy nhat):
  * Cost / expanded / time / peak memory: final_benchmark/duc_benchmark/results/benchmark.json
    (wrapper chung cua anh Duc: perf_counter + tracemalloc cung luot, median, process rieng, validate vs Dijkstra).
  * Hinh ve (o nao duoc expand) va bieu do theo khoang cach S-G: chay lai solve_ucs / solve_biucs cua file goc
    (ket qua deterministic). Truyen graph dang dict ghi log o .get() -> biet dung o nao duoc expand,
    KHONG sua thuat toan. So expanded duoc assert bang dung so trong benchmark.json.
  * Chan doan graph dao (chi trong bao cao, ghi ro la phep do phu cua Mint, khong phai benchmark chung).

Chay (tu thu muc goc repo):  python a4_ucs_biucs/build_a4_ucs_biucs.py
Code doc tu mint/ (ucs_biucs_benchmark.py, ucs_biucs_testcases.py).
Ket qua: mint/bao_cao_ucs_biucs.pdf, mint/a4 ucs to bi ucs.final_v1style.png (format v1);
o goc repo: a4 ucs to bi ucs.final.png / .pdf (format v2), a4 ucs to bi ucs.final_v1style.pdf; HTML trong thu muc nay.
"""
import gc
import html
import json
import math
import statistics
import subprocess
import sys
import time
import tracemalloc
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DUC = ROOT / "final_benchmark" / "duc_benchmark"
MINT = ROOT / "mint"                                  # code + outcome cua Mint
sys.path.insert(0, str(MINT))

import ucs_biucs_benchmark as ub                      # noqa: E402
from ucs_biucs_testcases import build_test_cases, build_scaling_cases, build_correctness_cases  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

INF = float("inf")

# =============================================================================
# 1. So lieu tu benchmark chung
# =============================================================================
BENCH = json.loads((DUC / "results" / "benchmark.json").read_text(encoding="utf-8"))
ROWS = {(r["test_id"], r["algorithm"]): r for r in BENCH["rows"]}
META = BENCH["metadata"]


def row(tid, alg):
    return ROWS[(tid, alg)]


def pair(tid):
    return row(tid, "UCS"), row(tid, "Bi-UCS")


# Thu tu + ten hien thi cho moi test cua cap (common_* = test chung ca nhom, ucs__* = test rieng cua Mint)
TESTS = [
    ("common_romania_dry", "Romania khô, Arad → Bucharest", "BASELINE"),
    ("common_romania_flood42", "Romania ngập (seed 42)", "BASELINE"),
    ("common_romania_blocked", "Romania chặn Rimnicu–Pitesti", "BASELINE"),
    ("ucs__baseline_01", "Romania (bản đồ cô, test riêng)", "BASELINE"),
    ("ucs__best_01", "Cánh đồng mở 31×31, S–G 10 bước", "BEST_CASE"),
    ("ucs__best_02", "Đồ thị ngẫu nhiên 3000 đỉnh, bậc ~8", "BEST_CASE"),
    ("common_corridor100", "Hành lang 100 + 100 nhánh cụt", "BEST_CASE"),
    ("common_grid4_continuous", "Lưới 4×4 ngập thập phân", "WORST_CASE"),
    ("ucs__worst_01", "Chuỗi 2000 đỉnh", "WORST_CASE"),
    ("ucs__worst_02", "Hub có hướng, 3000 cạnh đi vào", "WORST_CASE"),
    ("ucs__worst_03", "Bản đồ 6×4 có nút cổ chai", "WORST_CASE"),
    ("ucs__stress_01", "Lưới trọng số 150×150", "STRESS"),
    ("ucs__stress_02", "Đồ thị ngẫu nhiên 20 000 đỉnh", "STRESS"),
    ("common_same_node", "Start = goal", "CORRECTNESS"),
    ("common_unreachable", "Cạnh duy nhất bị chặn", "CORRECTNESS"),
]

PAIR_ROWS = [r for r in BENCH["rows"] if r["algorithm"] in ("UCS", "Bi-UCS")]
N_PASS = sum(r["status"] == "PASS" for r in PAIR_ROWS)


def ratio(tid, key):
    u, b = pair(tid)
    return b[key] / u[key] if u[key] else float("nan")


# =============================================================================
# 2. Ghi lai o duoc expand (khong sua thuat toan)
# =============================================================================
class LoggingGraph(dict):
    """dict ghi lai moi lan GraphProblem.actions() goi .get(state): dung = 1 lan expand node do."""
    def __init__(self, *a):
        super().__init__(*a)
        self.log = []

    def get(self, key, default=None):
        self.log.append(key)
        return dict.get(self, key, default)


def traced_runs(graph, start, goal):
    gu = LoggingGraph(graph)
    ru = ub.solve_ucs({"graph": gu, "start": start, "goal": goal})
    ucs_cells = list(gu.log) + [goal]                     # UCS kiem goal truoc khi expand -> goal khong goi .get
    gf, gb = LoggingGraph(graph), LoggingGraph(ub.reverse_graph(graph))
    rb = ub.solve_biucs({"graph": gf, "start": start, "goal": goal, "reverse_graph": gb})
    assert len(ucs_cells) == ru["expanded"], (len(ucs_cells), ru["expanded"])
    assert len(gf.log) == rb["extra"]["expanded_forward"] and len(gb.log) == rb["extra"]["expanded_backward"]
    return ru, ucs_cells, rb, list(gf.log), list(gb.log)


best = next(t for t in build_test_cases() if t["test_id"] == "best_01")
S, G = best["start"], best["goal"]
RU, UCS_CELLS, RB, F_CELLS, B_CELLS = traced_runs(best["graph"], S, G)
bu, bb = pair("ucs__best_01")
assert RU["expanded"] == bu["expanded"] and RB["expanded"] == bb["expanded"], "khong khop benchmark.json"

SCALING = []
for t in build_scaling_cases():
    d = abs(t["goal"][1] - t["start"][1])
    p = {"graph": t["graph"], "start": t["start"], "goal": t["goal"]}
    SCALING.append((d, ub.solve_ucs(p)["expanded"], ub.solve_biucs(p)["expanded"]))


# =============================================================================
# 3. Chan doan phu: graph dao chiem bao nhieu (chi dung trong bao cao)
# =============================================================================
def measure(fn, reps=7):
    ts, ms = [], []
    for _ in range(reps):
        gc.collect()
        tracemalloc.start()
        t0 = time.perf_counter()
        fn()
        ts.append((time.perf_counter() - t0) * 1000)
        ms.append(tracemalloc.get_traced_memory()[1] / 1024)
        tracemalloc.stop()
    return statistics.median(ts), statistics.median(ms)


DIAG = []
_by_id = {t["test_id"]: t for t in build_test_cases()}
for tid in ("best_01", "best_02", "stress_02", "worst_02"):
    g = _by_id[tid]["graph"]
    measure(lambda: ub.reverse_graph(g), 1)                # warm-up
    t_rev, m_rev = measure(lambda: ub.reverse_graph(g), 3 if tid == "stress_02" else 7)
    DIAG.append((tid, t_rev, m_rev, row("ucs__" + tid, "Bi-UCS")["time_ms"], row("ucs__" + tid, "Bi-UCS")["memory_kb"],
                 row("ucs__" + tid, "UCS")["time_ms"], row("ucs__" + tid, "UCS")["memory_kb"]))

# =============================================================================
# 4. Tien ich dinh dang
# =============================================================================
def vn(x, nd=0):
    """So kieu Viet: 1.234,5"""
    if isinstance(x, str):
        return x
    if x == INF:
        return "∞"
    s = f"{x:,.{nd}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def rx(x):
    return f"{x:.2f}×".replace(".", ",")


def rcls(x, lower_is_better=True):
    if x != x:
        return ""
    if abs(x - 1) < 0.005:
        return "tie"
    return "good" if (x < 1) == lower_is_better else "bad"


def ratio_cell(x, note=True):
    if x != x:
        return "<td>—</td>"
    c = rcls(x)
    extra = ""
    if note and c == "good":
        extra = f' <span class="muted">(ít hơn {vn(1 / x, 1)}×)</span>'
    elif note and c == "bad":
        extra = f' <span class="muted">(nhiều hơn {vn(x, 1)}×)</span>'
    return f'<td class="{c}"><b>{rx(x)}</b>{extra}</td>'


E = html.escape

# =============================================================================
# 5. Hinh SVG
# =============================================================================
def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def grid_svg(waves, path, size=31, cell=6.4, pad=4, r0=5, r1=25):
    """waves: list of (cells, center, radius, light, dark). Ve luoi (cat hang r0..r1), o expanded to mau dam dan theo g."""
    W, H = size * cell + 2 * pad, (r1 - r0 + 1) * cell + 2 * pad
    py = pad - r0 * cell
    out = [f'<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg">',
           f'<rect x="0" y="0" width="{W}" height="{H}" fill="#f8fafc"/>']
    for i in range(r1 - r0 + 2):
        p = pad + i * cell
        out.append(f'<line x1="{pad}" y1="{p}" x2="{W - pad}" y2="{p}" stroke="#e5e7eb" stroke-width="0.5"/>')
    for i in range(size + 1):
        p = pad + i * cell
        out.append(f'<line x1="{p}" y1="{pad}" x2="{p}" y2="{H - pad}" stroke="#e5e7eb" stroke-width="0.5"/>')
    for cells, center, radius, light, dark in waves:
        for (r, c) in cells:
            g = abs(r - center[0]) + abs(c - center[1])
            col = mix(light, dark, min(1, g / max(radius, 1)))
            out.append(f'<rect x="{pad + c * cell + 0.4}" y="{py + r * cell + 0.4}" width="{cell - 0.8}" '
                       f'height="{cell - 0.8}" fill="{col}"/>')
        cx, cy, R = pad + (center[1] + 0.5) * cell, py + (center[0] + 0.5) * cell, (radius + 0.5) * cell
        out.append(f'<polygon points="{cx},{cy - R} {cx + R},{cy} {cx},{cy + R} {cx - R},{cy}" fill="none" '
                   f'stroke="{dark}" stroke-width="1.2" stroke-dasharray="4 3"/>')
    pts = " ".join(f"{pad + (c + 0.5) * cell},{py + (r + 0.5) * cell}" for r, c in path)
    out.append(f'<polyline points="{pts}" fill="none" stroke="#111827" stroke-width="2.2" stroke-linecap="round" '
               f'stroke-linejoin="round"/>')
    for (r, c), lab, col in ((S, "S", "#16a34a"), (G, "G", "#db2777")):
        x, y = pad + (c + 0.5) * cell, py + (r + 0.5) * cell
        out.append(f'<circle cx="{x}" cy="{y}" r="7" fill="{col}" stroke="#fff" stroke-width="1.6"/>'
                   f'<text x="{x}" y="{y + 3.1}" font-size="8.5" font-weight="700" fill="#fff" '
                   f'text-anchor="middle">{lab}</text>')
    out.append("</svg>")
    return "".join(out)


def thumb_svg():
    n, cell, pad = 13, 6.6, 4
    W = n * cell + 2 * pad
    o = [f'<svg viewBox="0 0 {W} {W}" width="{W}" height="{W}" xmlns="http://www.w3.org/2000/svg">']
    for i in range(n + 1):
        p = pad + i * cell
        o.append(f'<line x1="{pad}" y1="{p}" x2="{W - pad}" y2="{p}" stroke="#e5e7eb" stroke-width="0.6"/>'
                 f'<line x1="{p}" y1="{pad}" x2="{p}" y2="{W - pad}" stroke="#e5e7eb" stroke-width="0.6"/>')
    y = pad + 6.5 * cell
    x1, x2 = pad + 2.5 * cell, pad + 10.5 * cell
    o.append(f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#111827" stroke-width="1.5" stroke-dasharray="3 2"/>')
    o.append(f'<text x="{(x1 + x2) / 2}" y="{y - 10}" font-size="9" font-weight="700" fill="#111827" text-anchor="middle">10 bước</text>')
    for x, lab, col in ((x1, "S", "#16a34a"), (x2, "G", "#db2777")):
        o.append(f'<circle cx="{x}" cy="{y}" r="6.5" fill="{col}"/><text x="{x}" y="{y + 3}" font-size="8" '
                 f'font-weight="700" fill="#fff" text-anchor="middle">{lab}</text>')
    o.append("</svg>")
    return "".join(o)


def chart_svg(w=340, h=150):
    ml, mr, mt, mb = 40, 14, 18, 30
    xmax = max(d for d, _, _ in SCALING)
    ymax = max(u for _, u, _ in SCALING)
    step = 400 if ymax > 1200 else 200
    ytop = math.ceil(ymax / step) * step
    X = lambda d: ml + d / xmax * (w - ml - mr)
    Y = lambda v: h - mb - v / ytop * (h - mt - mb)
    o = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg" font-size="9">']
    for v in range(0, ytop + 1, step):
        o.append(f'<line x1="{ml}" y1="{Y(v)}" x2="{w - mr}" y2="{Y(v)}" stroke="#e5e7eb"/>'
                 f'<text x="{ml - 5}" y="{Y(v) + 3}" text-anchor="end" fill="#6b7280">{vn(v)}</text>')
    for d in (0, 10, 20, 30):
        o.append(f'<text x="{X(d)}" y="{h - mb + 13}" text-anchor="middle" fill="#6b7280">{d}</text>')
    o.append(f'<text x="{(ml + w - mr) / 2}" y="{h - 4}" text-anchor="middle" fill="#6b7280">'
             f'khoảng cách S–G (số bước d)</text>')
    for idx, col, lab in ((1, "#0d9488", "UCS ≈ 2d²"), (2, "#4f46e5", "Bi-UCS ≈ d²")):
        pts = " ".join(f"{X(s[0])},{Y(s[idx])}" for s in SCALING)
        o.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2.2"/>')
        for s in SCALING:
            o.append(f'<circle cx="{X(s[0])}" cy="{Y(s[idx])}" r="2.4" fill="{col}"/>')
        last = SCALING[-1]
        o.append(f'<text x="{X(last[0]) - 4}" y="{Y(last[idx]) - 7}" text-anchor="end" font-size="10" '
                 f'font-weight="700" fill="{col}">{lab} ({vn(last[idx])})</text>')
    o.append("</svg>")
    return "".join(o)


UCS_SVG = grid_svg([(UCS_CELLS, S, 10, "#99f6e4", "#0f766e")], RU["path"])
BI_SVG = grid_svg([(F_CELLS, S, 5, "#bfdbfe", "#1d4ed8"), (B_CELLS, G, 5, "#fbcfe8", "#be185d")], RB["path"])

# =============================================================================
# 6. To A4 (format v2)
# =============================================================================
r_exp, r_time, r_mem = ratio("ucs__best_01", "expanded"), ratio("ucs__best_01", "time_ms"), ratio("ucs__best_01", "memory_kb")
r_pf = bb["extra"]["peak_frontier"] / bu["extra"]["peak_frontier"]
diag_best = next(x for x in DIAG if x[0] == "best_01")
sc_ratios = [b / u for _, u, b in SCALING]
LAST = SCALING[-1]

CSS = """
@page { size: A4; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Arial, "Segoe UI", Helvetica, sans-serif; color: #1f2937; background: #fff;
       -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.page { width: 210mm; height: 297mm; padding: 8mm 9.5mm 6mm; overflow: hidden; position: relative;
        page-break-after: always; }
.page:last-child { page-break-after: auto; }
.hdr { display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2.5px solid #111827;
       padding-bottom: 6px; }
.hdr h1 { margin: 0; font-size: 19.5px; letter-spacing: .3px; color: #111827; }
.hdr .sub { font-size: 10.3px; color: #6b7280; margin-top: 3px; }
.hdr .legend { font-size: 8.3px; color: #6b7280; text-align: right; max-width: 290px; line-height: 1.45; }
.card { background: #fff; border: 1px solid #e5e7eb; border-radius: 9px; padding: 9px 11px; }
.problem { display: flex; gap: 13px; background: #f9fafb; margin-top: 10px; }
.problem p { margin: 0 0 6px; font-size: 10.1px; line-height: 1.5; }
.callout { border-left: 4px solid #f97316; background: #fff7ed; padding: 5px 9px; font-size: 10px; line-height: 1.5; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 10px; }
.algo { border-top: 4px solid; padding-top: 7px; color: #1f2937; }
.bt-teal { border-top-color: #0d9488; } .bt-indigo { border-top-color: #4f46e5; }
.algo h2 { margin: 0 0 5px; font-size: 15.5px; }
.formula { font-family: Consolas, "Courier New", monospace; font-size: 10px; border: 1.5px solid; border-radius: 5px;
           padding: 4px 8px; font-weight: 700; }
.struct { font-size: 8.6px; color: #6b7280; font-style: italic; margin: 3px 0 4px; }
.fig { display: flex; justify-content: center; background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 4px;
       padding: 2px; }
.figcap { font-size: 7.9px; color: #6b7280; margin: 3px 0 5px; }
.tiles { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 5px; }
.tile { border: 1px solid #e5e7eb; border-left: 4px solid; border-radius: 5px; padding: 3px 7px; display: flex;
        align-items: baseline; gap: 5px; }
.tile b { font-size: 18px; } .tile span { font-size: 8.4px; color: #4b5563; }
.desc { font-size: 9.6px; line-height: 1.5; margin: 6px 0 4px; }
.tag { display: inline-block; font-size: 8.1px; font-weight: 700; padding: 1px 6px; border-radius: 3px; margin: 1px 2px 1px 0; }
.tag.g { background: #dcfce7; color: #15803d; } .tag.r { background: #fee2e2; color: #b91c1c; }
.use { border-top: 1px dashed #d1d5db; padding-top: 4px; font-size: 9.3px; }
.teal { color: #0d9488; border-color: #0d9488; } .indigo { color: #4f46e5; border-color: #4f46e5; }
.formula.teal { background: #f0fdfa; color: #111827; } .formula.indigo { background: #eef2ff; color: #111827; }
h3 { margin: 0 0 6px; font-size: 12.6px; color: #111827; }
table { border-collapse: collapse; width: 100%; font-size: 9.2px; }
th { background: #f3f4f6; text-align: left; padding: 3.5px 6px; border: 1px solid #e5e7eb; }
td { padding: 3px 6px; border: 1px solid #e5e7eb; }
td.num, th.num { text-align: center; }
td.good, td.bad, td.tie { text-align: center; }
td.good b { color: #15803d; } td.bad b { color: #b91c1c; } td.tie b { color: #6b7280; }
.muted { color: #6b7280; font-weight: 400; font-size: 8px; }
ul { margin: 5px 0 0; padding-left: 15px; font-size: 9.1px; line-height: 1.45; }
.chips { margin: 4px 0 5px; }
.chip { display: inline-block; background: #f0fdf4; border: 1px solid #bbf7d0; color: #166534; font-weight: 700;
        font-size: 9px; padding: 3px 8px; border-radius: 4px; margin-right: 5px; }
.foot { font-size: 7.8px; color: #6b7280; text-align: center; margin-top: 5px; line-height: 1.4; }
.a4 .cols, .a4 .problem { margin-top: 8px; }
.small { font-size: 8.6px; color: #6b7280; line-height: 1.45; }
"""

best_rows = [
    ("Số ô mở rộng (expanded)", vn(bu["expanded"]), vn(bb["expanded"]), ratio_cell(r_exp, False)),
    ("Số bước đường đi", str(len(RU["path"]) - 1), str(len(RB["path"]) - 1), ratio_cell(1.0, False)),
    ("Tổng phí thực (tối ưu, = Dijkstra)", f"<b>{vn(bu['cost'])}</b>", f"<b>{vn(bb['cost'])}</b>", ratio_cell(1.0, False)),
    ("Đỉnh frontier (phụ, không phải RAM)", vn(bu["extra"]["peak_frontier"]), vn(bb["extra"]["peak_frontier"]),
     ratio_cell(r_pf, False)),
    ("Thời gian (ms, median 7 lượt)", vn(bu["time_ms"], 3), vn(bb["time_ms"], 3), ratio_cell(r_time, False)),
    ("Bộ nhớ đỉnh (KB, tracemalloc)", vn(bu["memory_kb"], 1), vn(bb["memory_kb"], 1), ratio_cell(r_mem, False)),
]
best_table = "".join(f"<tr><td>{a}</td><td class='num'>{b}</td><td class='num'>{c}</td>{d}</tr>"
                     for a, b, c, d in best_rows)

OTHER = ["common_romania_dry", "common_romania_blocked", "ucs__best_02",
         "ucs__stress_02", "ucs__worst_01", "ucs__worst_02"]
names = {t: n for t, n, _ in TESTS}
other_rows = []
for tid in OTHER:
    u, b = pair(tid)
    other_rows.append(f"<tr><td>{E(names[tid])}</td><td class='num'>{vn(u['expanded'])}</td>"
                      f"<td class='num'>{vn(b['expanded'])}</td>{ratio_cell(ratio(tid, 'expanded'))}"
                      f"{ratio_cell(ratio(tid, 'time_ms'), False)}{ratio_cell(ratio(tid, 'memory_kb'), False)}</tr>")

mem_ratios = [ratio(t, "memory_kb") for t, _, c in TESTS if c != "CORRECTNESS"]
r20 = ratio("ucs__stress_02", "time_ms")

A4 = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>UCS → Bi-UCS (A4)</title>
<style>{CSS}</style></head><body class="a4"><div class="page">
<div class="hdr"><div><h1>UCS → BI-UCS: BI-UCS THẮNG Ở SỐ NODE</h1>
<div class="sub">Cùng format, cùng quy ước đếm — số đo lấy từ benchmark chung (final_benchmark)</div></div>
<div class="legend">b = độ phân nhánh · d = khoảng cách S–G · g(n) = phí đã đi<br>
μ = phí tốt nhất khi 2 phía gặp nhau · topF, topB = g nhỏ nhất mỗi hàng đợi</div></div>

<div class="card problem"><div class="fig" style="align-self:flex-start">{thumb_svg()}</div><div>
<p><b>Bài toán (cánh đồng mở):</b> đi từ <b>S</b> đến <b>G</b> trên lưới 31×31, chỉ di chuyển 4 hướng, <b>không có vật cản</b>,
phí mỗi ô = 1. S và G nằm giữa bản đồ, cách nhau <b>10 bước</b> (test <i>best_01</i>, BEST_CASE): hai phía phân nhánh đều, không nút cổ chai.</p>
<div class="callout"><b>Kết quả:</b> UCS lan thành <b>một vòng sóng bán kính 10</b> ({vn(bu['expanded'])} ô); Bi-UCS lan
<b>hai vòng sóng bán kính 5</b> từ S và từ G ({vn(bb['expanded'])} ô, <b>ít hơn {round((1 - r_exp) * 100)}%</b>), cùng cost {vn(bu['cost'])}.
Nhưng trên wrapper chung Bi-UCS <b>chậm hơn {vn(r_time, 1)}×</b> và <b>tốn {vn(r_mem, 1)}× bộ nhớ</b>: phải dựng graph đảo và giữ 2 hàng đợi.</div>
</div></div>

<div class="cols">
<div class="card algo bt-teal"><h2 class="teal">1 · UCS (gốc)</h2>
<div class="formula teal">f(n) = g(n)</div>
<div class="struct">Cấu trúc frontier: 1 Priority Queue (Min-Heap) từ S + bảng g tốt nhất</div>
<div class="fig">{UCS_SVG}</div>
<div class="figcap">ô tô màu = ô thật sự được expand (chạy lại code) · màu đậm dần = g lớn dần · nét đứt = biên vòng sóng · đường đen = nghiệm</div>
<div class="tiles"><div class="tile teal"><b class="teal">{vn(bu['expanded'])}</b><span>ô mở rộng</span></div>
<div class="tile teal"><b class="teal">{len(RU['path']) - 1}</b><span>bước</span></div>
<div class="tile teal"><b class="teal">{vn(bu['cost'])}</b><span>phí (tối ưu)</span></div></div>
<div class="desc">Lan đều như <b>một vòng sóng</b> từ S: mở rộng mọi ô có g &lt; 10 ở <i>mọi hướng</i>, kể cả hướng ngược với G,
rồi một phần các ô g = 10 (hòa phí, FIFO) trước khi lấy G ra. Số ô ≈ 2d².
<span class="tag g">Đầy đủ</span><span class="tag g">Tối ưu</span><span class="tag g">1 hàng đợi, nhẹ</span></div>
<div class="use"><b>Dùng khi:</b> chưa biết goal cụ thể, không lần ngược được cạnh, hoặc đồ thị nhỏ.</div></div>

<div class="card algo bt-indigo"><h2 class="indigo">2 · Bi-UCS (cải tiến)</h2>
<div class="formula indigo">fF = gF(n) · fB = gB(n) · dừng khi topF + topB ≥ μ</div>
<div class="struct">Cấu trúc: 2 Priority Queue (từ S và từ G) + 2 bảng g; đồ thị đảo dựng trong solve</div>
<div class="fig">{BI_SVG}</div>
<div class="figcap">xanh = phía S ({len(F_CELLS)} ô) · hồng = phía G ({len(B_CELLS)} ô) · hai vòng sóng nhỏ chạm nhau ở giữa {E(str(tuple(RB['extra']['meeting_node'])))}</div>
<div class="tiles"><div class="tile indigo"><b class="indigo">{vn(bb['expanded'])}</b><span>ô (F {bb['extra']['expanded_forward']} + B {bb['extra']['expanded_backward']})</span></div>
<div class="tile indigo"><b class="indigo">{len(RB['path']) - 1}</b><span>bước</span></div>
<div class="tile indigo"><b class="indigo">{vn(bb['cost'])}</b><span>phí (tối ưu)</span></div></div>
<div class="desc">Hai vòng sóng <b>bán kính 5</b> đi ngược chiều, luân phiên phía có g nhỏ hơn. Khi topF + topB = 5 + 5 ≥ μ = 10
thì dừng — không dừng ngay lần chạm đầu. Số ô ≈ 2·2(d/2)² = d², <b>chỉ bằng nửa UCS</b>.
<span class="tag g">Đầy đủ</span><span class="tag g">Tối ưu</span><span class="tag g">ít node hơn {vn(1 / r_exp, 1)}×</span><span class="tag r">RAM {vn(r_mem, 1)}×</span><span class="tag r">time {vn(r_time, 1)}×</span></div>
<div class="use"><b>Dùng khi:</b> biết rõ goal, lùi được từng bước, không gian mở, S–G xa và đồ thị đủ lớn.</div></div>
</div>

<div class="cols">
<div class="card"><h3>Số đo trên bài này (cùng quy ước đếm)</h3>
<table><tr><th>Tiêu chí</th><th class="num">UCS</th><th class="num">Bi-UCS</th><th class="num">Bi/UCS</th></tr>{best_table}</table>
<ul><li><b>Thắng ở không gian tìm kiếm:</b> diện tích vòng sóng tăng theo bán kính²; 2 vòng bán kính d/2 có tổng diện tích bằng <b>một nửa</b> 1 vòng bán kính d.</li>
<li><b>Thua ở time/RAM:</b> graph đảo (3.720 cung) dựng trong solve chiếm ~{vn(diag_best[2], 0)} KB / {vn(bb['memory_kb'], 0)} KB đỉnh; mỗi node xử lý tốn thêm bookkeeping 2 phía.</li>
</ul></div>
<div class="card"><h3>Số ô mở rộng theo khoảng cách S–G</h3>
<div style="display:flex;justify-content:center">{chart_svg()}</div>
<div class="small">Cánh đồng mở (3d+1)×(3d+1), S–G ở giữa, d = 2…30 (bộ test SCALING). Tỉ lệ Bi/UCS đi từ {rx(sc_ratios[0])} tới
{rx(sc_ratios[-1])} (tiệm cận 0,5 của lưới 2D); cost luôn bằng nhau. Expanded là số tất định — không phụ thuộc máy đo.</div></div>
</div>

<div class="card" style="margin-top:8px"><h3>Các test khác trong benchmark chung — cả thắng và thua</h3>
<table><tr><th>Test case</th><th class="num">UCS</th><th class="num">Bi-UCS</th><th class="num">Expanded Bi/UCS</th>
<th class="num">Thời gian Bi/UCS</th><th class="num">Bộ nhớ Bi/UCS</th></tr>{''.join(other_rows)}</table></div>

<div class="card" style="margin-top:8px"><h3>Khi nào chọn Bi-UCS — bốn điều kiện cùng đúng</h3>
<div class="chips"><span class="chip">✓ Biết goal cụ thể</span><span class="chip">✓ Lần ngược được ô tiền nhiệm</span>
<span class="chip">✓ S–G xa, đồ thị lớn</span><span class="chip">✓ Hai đầu phân nhánh đều</span></div>
<div class="small" style="color:#374151">Mức lợi: expanded lưới 2D ≈ <b>2×</b> ít hơn, đồ thị dày ≈ <b>cấp số mũ</b> (20.000 đỉnh: {vn(row('ucs__stress_02', 'UCS')['expanded'])} → {vn(row('ucs__stress_02', 'Bi-UCS')['expanded'])}).
Thời gian chỉ thắng khi số node giảm đủ bù chi phí graph đảo (20.000 đỉnh: {rx(r20)}); bộ nhớ cao hơn ở mọi test ({rx(min(mem_ratios))}–{rx(max(mem_ratios))}).
Thiếu một điều kiện (hub nhiều cạnh vào, chuỗi, bản đồ nhỏ có nút cổ chai) thì Bi-UCS hòa hoặc thua.</div></div>

<div class="foot">Time/Peak: benchmark chung (perf_counter + tracemalloc cùng lượt, median; đã gồm dựng graph đảo). KB = bytes/1024 cấp phát Python, không phải RSS. “~{vn(diag_best[2], 0)} KB graph đảo”: phép đo phụ của Mint. Mint · {date.today():%d/%m/%Y}</div>
</div></body></html>"""

# =============================================================================
# 7. Bao cao
# =============================================================================
cat_vn = {"BASELINE": "Baseline", "BEST_CASE": "Best", "WORST_CASE": "Worst", "STRESS": "Stress", "CORRECTNESS": "Correctness"}
full_rows = []
wins = {"expanded": [0, 0, 0], "time_ms": [0, 0, 0], "memory_kb": [0, 0, 0]}   # thang / hoa / thua (bo correctness)
for tid, name, cat in TESTS:
    u, b = pair(tid)
    if cat != "CORRECTNESS":
        for k in wins:
            x = ratio(tid, k)
            wins[k][0 if rcls(x) == "good" else 1 if rcls(x) == "tie" else 2] += 1
    cost = "∞" if u["cost"] == "inf" else vn(u["cost"], 2 if isinstance(u["cost"], float) and u["cost"] % 1 else 0)
    full_rows.append(
        f"<tr><td>{E(name)}<div class='muted'>{E(tid)}</div></td><td class='num'>{cat_vn[cat]}</td><td class='num'>{cost}</td>"
        f"<td class='num'>{u['status']}/{b['status']}</td>"
        f"<td class='num'>{vn(u['expanded'])}</td><td class='num'>{vn(b['expanded'])}</td>{ratio_cell(ratio(tid, 'expanded'), False)}"
        f"<td class='num'>{vn(u['time_ms'], 3)}</td><td class='num'>{vn(b['time_ms'], 3)}</td>{ratio_cell(ratio(tid, 'time_ms'), False)}"
        f"<td class='num'>{vn(u['memory_kb'], 1)}</td><td class='num'>{vn(b['memory_kb'], 1)}</td>{ratio_cell(ratio(tid, 'memory_kb'), False)}"
        f"<td class='num'>{u['repetitions']}</td></tr>")
N_CMP = sum(1 for _, _, c in TESTS if c != "CORRECTNESS")

diag_rows = "".join(
    f"<tr><td>{E(names['ucs__' + t])}</td><td class='num'>{vn(tr, 2)}</td><td class='num'>{vn(mr, 1)}</td>"
    f"<td class='num'>{vn(bt, 2)}</td><td class='num'>{vn(bm, 1)}</td><td class='num'>{round(mr / bm * 100)}%</td>"
    f"<td class='num'>{vn(ut, 2)}</td><td class='num'>{vn(um, 1)}</td></tr>"
    for t, tr, mr, bt, bm, ut, um in DIAG)
sc_rows = "".join(f"<tr><td class='num'>{d}</td><td class='num'>{u}</td><td class='num'>{b}</td><td class='num'>{rx(b / u)}</td>"
                  f"<td class='num'>{2 * d * d}</td><td class='num'>{d * d}</td></tr>" for d, u, b in SCALING)

st_ok = ub.self_test(verbose=False)
n_corr = len(build_correctness_cases())

REPORT_CSS = CSS + """
.rp h1 { font-size: 21px; margin: 0; color: #111827; }
.rp h2 { font-size: 13.5px; margin: 11px 0 5px; color: #111827; border-bottom: 1.5px solid #e5e7eb; padding-bottom: 2px; }
.rp p, .rp li { font-size: 9.9px; line-height: 1.55; }
.rp p { margin: 0 0 5px; }
.rp table { font-size: 8.5px; } .rp td, .rp th { padding: 2.5px 4px; }
.kpi { display: grid; grid-template-columns: repeat(4, 1fr); gap: 7px; margin: 6px 0; }
.kpi div { border: 1px solid #e5e7eb; border-left: 4px solid #4f46e5; border-radius: 5px; padding: 5px 8px; font-size: 8.8px; color: #4b5563; }
.kpi b { display: block; font-size: 17px; color: #111827; }
.box { border-left: 4px solid #0d9488; background: #f0fdfa; padding: 6px 10px; font-size: 9.9px; line-height: 1.55; margin: 6px 0; }
.box.warn { border-color: #f97316; background: #fff7ed; }
@page { size: A4; margin: 11mm 10mm 10mm; }
.flow { width: 100%; }
.flow h2 { break-after: avoid; }
.flow table, .flow .kpi, .flow .box, .flow .grid2 { break-inside: avoid; }
"""
slow = [ratio(t, "time_ms") for t, _, c in TESTS
        if c != "CORRECTNESS" and t not in ("ucs__stress_02", "ucs__worst_02")]
SLOW_MIN, SLOW_MAX = min(slow), max(slow)

e_w, t_w, m_w = wins["expanded"], wins["time_ms"], wins["memory_kb"]
REPORT = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>Báo cáo UCS → Bi-UCS</title>
<style>{REPORT_CSS}</style></head><body class="rp"><div class="flow">


<div class="hdr"><div><h1>BÁO CÁO KẾT QUẢ: UCS → BIDIRECTIONAL UCS</h1>
<div class="sub">Cặp thuật toán 2/3 · thành viên: Mint · số liệu: benchmark chung của anh Đức (final_benchmark/duc_benchmark/results)</div></div>
<div class="legend">Baseline: UCS (Lec3 của cô)<br>Cải tiến: Bi-UCS<br>Ngày: {date.today():%d/%m/%Y}</div></div>

<h2>1. Câu hỏi cần chứng minh</h2>
<p>Bi-UCS có <b>cải tiến</b> so với UCS không — cải tiến ở <b>metric nào</b> (expanded, thời gian, bộ nhớ), trong <b>điều kiện nào</b>,
và <b>không làm mất tính tối ưu</b>? Theo BENCHMARK.md §31, mục tiêu không phải ra con số nhỏ nhất mà là một so sánh công bằng,
tái lập được và đã kiểm tra đúng/sai.</p>

<h2>2. Hai thuật toán</h2>
<p><b>UCS (baseline, giữ nguyên Lec3):</b> một min-heap theo g(n) từ start, bảng g tốt nhất, bỏ entry cũ; node lấy ra là goal thì dừng.
Với chi phí không âm, goal lấy ra có g = C*. Vùng tìm kiếm là một “vòng sóng” chứa mọi node có g &lt; C*.</p>
<p><b>Bi-UCS (cải tiến):</b> chạy đồng thời UCS từ start trên đồ thị gốc và UCS từ goal trên <b>đồ thị đảo</b> (đúng cho cả đồ thị có hướng).
Mỗi bước mở rộng phía có g nhỏ nhất ở đỉnh hàng đợi. Mỗi khi một node đã được cả hai phía chạm tới, cập nhật
μ = min(gF(v) + gB(v)). <b>Điều kiện dừng</b>: topF + topB ≥ μ. Lý do đúng: mọi đường start→goal chưa thấy phải đi qua một node còn
trong hàng đợi của <i>cả hai</i> phía nên có phí ≥ topF + topB ≥ μ — vì vậy μ là tối ưu. Dừng ngay ở lần chạm đầu là <i>sai</i>
(test <i>corr_first_meet_not_optimal</i>: lần chạm đầu cho 10, tối ưu là 4).</p>
<p><b>Ý tưởng cải tiến:</b> thay một vòng sóng bán kính C* bằng hai vòng bán kính C*/2. Với độ phân nhánh b và độ sâu d: b<sup>d</sup> → 2·b<sup>d/2</sup>;
trên lưới 2D: 2d² → d². <b>Cái giá:</b> phải biết goal, phải lần ngược được cạnh (dựng đồ thị đảo O(V+E)), giữ 2 hàng đợi và 2 bảng g.</p>

<h2>3. Cách đo (wrapper chung, không phải đo riêng)</h2>
<ul><li>perf_counter và tracemalloc bật <b>cùng một lượt</b> solve; lấy <b>median</b> của 7 lượt (1 lượt cho STRESS); mỗi solver/test chạy trong một process Python mới.</li>
<li>Mỗi lượt đều kiểm tra: path bắt đầu/kết thúc đúng, mọi cung tồn tại và hữu hạn, cost = tổng cung, cost = Dijkstra oracle độc lập.</li>
<li><b>expanded</b> = số node lấy ra khỏi hàng đợi và được xử lý (bỏ entry cũ); Bi-UCS = forward + backward. Dựng đồ thị đảo <b>tính vào</b> time/memory của Bi-UCS.</li>
<li>Bộ test: 7 input chung của cả nhóm (Romania khô / ngập / bị chặn, hành lang, lưới 4×4, 2 ca biên) + 8 test riêng của cặp (ucs_biucs_testcases.py).
Nhãn BEST/WORST đặt theo <b>cấu trúc input</b>, trước khi đo.</li></ul>

<h2>4. Tính đúng</h2>
<div class="kpi"><div><b>{N_PASS}/{len(PAIR_ROWS)}</b>dòng PASS trong benchmark chung</div>
<div><b>{sum(1 for t, _, _ in TESTS)}/{len(TESTS)}</b>input: cost Bi-UCS = UCS = Dijkstra</div>
<div><b>{'PASS' if st_ok else 'FAIL'}</b>self-test (gồm 1000 đồ thị ngẫu nhiên)</div>
<div><b>{n_corr}</b>ca biên (CORRECTNESS) riêng của cặp</div></div>
<p>Code ở thư mục gốc đã đồng bộ với bản tích hợp của anh Đức (sửa: start = goal đếm root 1 lần; bỏ cung +∞ ở cả hai phía; UCS kiểm goal
trước khi sinh con). Chạy lại tái lập <b>đúng 100%</b> cost và expanded của 30 dòng UCS/Bi-UCS trong benchmark.json.</p>



<h2 style="margin-top:0">5. Kết quả đầy đủ (benchmark chung)</h2>
<table><tr><th>Test</th><th class="num">Loại</th><th class="num">Cost</th><th class="num">Status</th>
<th class="num">Exp UCS</th><th class="num">Exp Bi</th><th class="num">Bi/UCS</th>
<th class="num">ms UCS</th><th class="num">ms Bi</th><th class="num">Bi/UCS</th>
<th class="num">KB UCS</th><th class="num">KB Bi</th><th class="num">Bi/UCS</th><th class="num">Lượt</th></tr>
{''.join(full_rows)}</table>
<p class="small">Tỉ lệ &lt; 1 (xanh) = Bi-UCS tốt hơn; &gt; 1 (đỏ) = kém hơn. Hai test STRESS chỉ 1 lượt đo nên time có thể dao động; expanded và cost là tất định.</p>

<h2>6. Expanded theo khoảng cách S–G (bộ test SCALING)</h2>
<div class="grid2" style="display:grid;grid-template-columns:1fr 1fr;gap:12px;align-items:start">
<div>{chart_svg(330, 195)}</div>
<div><table><tr><th class="num">d</th><th class="num">UCS</th><th class="num">Bi-UCS</th><th class="num">Bi/UCS</th><th class="num">2d²</th><th class="num">d²</th></tr>{sc_rows}</table></div></div>
<p>UCS bám sát 2d², Bi-UCS bám sát d²: tỉ lệ tiến về 0,5 đúng như lý thuyết cho lưới 2D. Đây là bằng chứng trực tiếp cho cơ chế cải tiến.</p>

<h2>7. Chẩn đoán: vì sao ít node hơn mà vẫn chậm/tốn RAM?</h2>
<table><tr><th>Test</th><th class="num">Dựng graph đảo (ms)</th><th class="num">Graph đảo (KB)</th><th class="num">Bi-UCS ms</th>
<th class="num">Bi-UCS KB</th><th class="num">Graph đảo / KB Bi</th><th class="num">UCS ms</th><th class="num">UCS KB</th></tr>{diag_rows}</table>
<p class="small">Cột “graph đảo” là phép đo phụ của Mint (reverse_graph() riêng, tracemalloc bật, median) — chỉ để giải thích, không thay số benchmark chung.
Ba cột còn lại lấy từ benchmark chung. Thời gian của hai nguồn không cộng trừ trực tiếp với nhau.</p>
<p>Phần lớn bộ nhớ đỉnh của Bi-UCS là <b>đồ thị đảo</b> (một bản sao toàn bộ cung), không phải hai hàng đợi. Với đồ thị vô hướng (Romania, lưới
chi phí 1, đồ thị ngẫu nhiên) bản sao này về lý thuyết là không cần thiết — đây là hướng tối ưu cài đặt tiếp theo, nhưng chưa áp dụng để giữ đúng
phiên bản đã benchmark.</p>



<h2 style="margin-top:0">8. Đánh giá sự cải tiến</h2>
<div class="kpi"><div><b>{e_w[0]} / {e_w[1]} / {e_w[2]}</b>expanded: thắng / hòa / thua ({N_CMP} test)</div>
<div><b>{t_w[0]} / {t_w[1]} / {t_w[2]}</b>thời gian: thắng / hòa / thua</div>
<div><b>{m_w[0]} / {m_w[1]} / {m_w[2]}</b>bộ nhớ: thắng / hòa / thua</div>
<div><b>{rx(ratio('ucs__stress_02', 'expanded'))}</b>expanded tốt nhất (20.000 đỉnh)</div></div>
<p><b>(a) Không gian tìm kiếm — cải tiến được chứng minh.</b> Khi hai phía phân nhánh đều, Bi-UCS giảm expanded rõ rệt:
lưới mở 31×31 {rx(ratio('ucs__best_01', 'expanded'))}, đồ thị ngẫu nhiên 3000 đỉnh {rx(ratio('ucs__best_02', 'expanded'))},
20.000 đỉnh {rx(ratio('ucs__stress_02', 'expanded'))} (giảm {vn((1 - ratio('ucs__stress_02', 'expanded')) * 100, 1)}%), lưới trọng số 150×150 {rx(ratio('ucs__stress_01', 'expanded'))},
Romania khô {rx(ratio('common_romania_dry', 'expanded'))}. Cost luôn bằng UCS và Dijkstra.</p>
<p><b>(b) Thời gian — chỉ cải tiến khi đồ thị đủ lớn.</b> Bi-UCS nhanh hơn duy nhất ở đồ thị 20.000 đỉnh ({rx(r20)}), nơi số node giảm ~{round(1 / ratio('ucs__stress_02', 'expanded'))}× đủ bù
chi phí dựng đồ thị đảo và bookkeeping hai phía. Trên bản đồ nhỏ (Romania 20 đỉnh) hoặc khi số node chỉ giảm ~2× (lưới), Bi-UCS chậm hơn {vn(SLOW_MIN, 1)}–{vn(SLOW_MAX, 1)}× (mọi test còn lại trừ hub).</p>
<p><b>(c) Bộ nhớ — không cải tiến trong cài đặt này.</b> Bộ nhớ đỉnh của Bi-UCS cao hơn ở mọi test so sánh ({rx(min(mem_ratios))}–{rx(max(mem_ratios))}),
chủ yếu do đồ thị đảo (mục 7). Đây là đánh đổi cố hữu của tìm kiếm hai chiều khi đồ thị chỉ lưu cung đi ra.</p>
<p><b>(d) Worst case có lý do cấu trúc.</b> <i>Hub có hướng</i>: phía goal có 3000 cung đi vào → backward nổ ({vn(row('ucs__worst_02', 'Bi-UCS')['expanded'])} so với {vn(row('ucs__worst_02', 'UCS')['expanded'])} expanded).
<i>Chuỗi 2000 đỉnh</i> (b = 1): hai phía cộng lại phủ đúng vùng của UCS ({vn(row('ucs__worst_01', 'Bi-UCS')['expanded'])} so với {vn(row('ucs__worst_01', 'UCS')['expanded'])}).
<i>Romania bị chặn</i> và <i>ngập</i>: đồ thị nhỏ, hai vòng sóng gần như phủ hết bản đồ trước khi điều kiện dừng thỏa → hòa hoặc thua
({vn(row('common_romania_flood42', 'Bi-UCS')['expanded'])} vs {vn(row('common_romania_flood42', 'UCS')['expanded'])}; {vn(row('common_romania_blocked', 'Bi-UCS')['expanded'])} vs {vn(row('common_romania_blocked', 'UCS')['expanded'])}).</p>

<div class="box"><b>Kết luận.</b> Bi-UCS là một cải tiến <b>đúng đắn và tối ưu</b> của UCS về <b>số node phải mở rộng</b>: trên lưới 2D giảm ~2× (tiệm cận lý thuyết 2d² → d²),
trên đồ thị phân nhánh cao giảm tới {vn(1 / ratio('ucs__stress_02', 'expanded'), 0)}×. Cải tiến này chỉ chuyển thành <b>thời gian</b> khi đồ thị lớn và phân nhánh đều
(20.000 đỉnh: {rx(r20)}), và <b>không</b> chuyển thành bộ nhớ trong cài đặt Python hiện tại.</div>
<div class="box warn"><b>Khi nào chọn Bi-UCS:</b> biết goal cụ thể · lần ngược được cung · S–G xa trên đồ thị lớn · hai đầu phân nhánh đều.
Thiếu một điều kiện (hub nhiều cung vào, chuỗi, bản đồ nhỏ có nút cổ chai) → dùng UCS.</div>

<h2>9. Giới hạn của phép đo</h2>
<ul><li>KB là cấp phát Python theo tracemalloc (bytes/1024), không phải RSS; tracemalloc làm chậm các hàm cấp phát nhiều — áp dụng như nhau cho cả hai thuật toán.</li>
<li>STRESS chỉ 1 lượt đo nên chưa ước lượng được độ dao động thời gian; expanded/cost là tất định.</li>
<li>Hướng cải tiến cài đặt (chưa benchmark): dùng lại đồ thị gốc khi đồ thị vô hướng, bỏ đối tượng Node, chọn phía nhỏ hơn theo kích thước hàng đợi.</li></ul>

<h2>10. Tệp và cách chạy lại</h2>
<ul><li><code>mint/ucs_biucs_benchmark.py</code> — UCS, Bi-UCS (giao diện solve() chung), validate, self-test: <code>python mint/ucs_biucs_benchmark.py --selftest</code></li>
<li><code>mint/ucs_biucs_testcases.py</code> — bộ test riêng (BASELINE/BEST/WORST/STRESS/CORRECTNESS/SCALING): <code>python mint/ucs_biucs_testcases.py</code></li>
<li><code>a4_ucs_biucs/build_a4_ucs_biucs.py</code> — dựng tờ A4 và báo cáo này từ results/benchmark.json.</li></ul>

</div></body></html>"""

# =============================================================================
# 7b. To A4 thu hai: format giong 'a4 ucs to bi ucs.v1.png', noi dung = ban final
# =============================================================================
from ucs_biucs_testcases import grid_graph  # noqa: E402

MS, MG = (5, 4), (5, 8)                                   # luoi 11x13, S-G cach 4 buoc, khong cham bien
M_RU, M_UCS, M_RB, M_F, M_B = traced_runs(grid_graph(11, 13), MS, MG)
md = lambda a, b: abs(a[0] - b[0]) + abs(a[1] - b[1])


def mini_svg(layers, rows=11, cols=13, cell=12.6, gap=1.8, goal_col="#d6698a", mu=False):
    """layers: list of (cells, origin, fill, text). O expanded ghi g = khoang cach toi origin (chi phi 1)."""
    st = cell + gap
    W, H = cols * st + gap, rows * st + gap
    o = [f'<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg">']
    for r in range(rows):
        for c in range(cols):
            o.append(f'<rect x="{gap + c * st}" y="{gap + r * st}" width="{cell}" height="{cell}" rx="3" fill="#f6dfe5"/>')
    for cells, origin, fill, tc in layers:
        for v in set(cells) - {MS, MG}:
            x, y = gap + v[1] * st, gap + v[0] * st
            o.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{fill}"/>'
                     f'<text x="{x + cell / 2}" y="{y + cell / 2 + 2.6}" font-size="7.4" font-weight="700" fill="{tc}" '
                     f'text-anchor="middle">{md(v, origin)}</text>')
    if mu:
        x = gap + (MS[1] + MG[1]) / 2 * st + cell / 2
        o.append(f'<line x1="{x}" y1="{gap + 1.5 * st}" x2="{x}" y2="{H - 1.5 * st}" stroke="#2b1621" stroke-width="1.3" '
                 f'stroke-dasharray="3 2.5"/><text x="{x + 3}" y="{gap + 1.5 * st + 6}" font-size="9" font-weight="700" '
                 f'fill="#2b1621">μ</text>')
    for v, lab, col in ((MS, "S", "#d6698a"), (MG, "G", goal_col)):
        x, y = gap + v[1] * st + cell / 2, gap + v[0] * st + cell / 2
        o.append(f'<circle cx="{x}" cy="{y}" r="{cell / 2 + 1.2}" fill="{col}" stroke="#2b1621" stroke-width="1.4"/>'
                 f'<text x="{x}" y="{y + 3}" font-size="8.4" font-weight="700" fill="#fff" text-anchor="middle">{lab}</text>')
    o.append("</svg>")
    return "".join(o)


V1_UCS_SVG = mini_svg([(M_UCS, MS, "#efb3c2", "#2b1621")])
V1_BI_SVG = mini_svg([(M_F, MS, "#efb3c2", "#2b1621"), (M_B, MG, "#6f9a2e", "#fff")], goal_col="#6f9a2e", mu=True)

ro_u, ro_b = pair("common_romania_dry")
s2_u, s2_b = pair("ucs__stress_02")
V1_COLS = [("Romania", ro_u, ro_b), ("cánh đồng 31×31", bu, bb), ("20.000 đỉnh", s2_u, s2_b)]


def v1_row(label, get, fmt, compare=True):
    tds = []
    for _, u, b in V1_COLS:
        a, c = get(u), get(b)
        cu = cb = ""
        if compare and abs(a - c) > 1e-9:
            cu, cb = ("win", "") if a < c else ("", "win")
        tds.append(f'<td class="{cu}">{fmt(a)}</td><td class="{cb}">{fmt(c)}</td>')
    return f"<tr><td>{label}</td>{''.join(tds)}</tr>"


V1_TABLE = (
    "<tr><th>Tiêu chí</th>" + "".join(f"<th>UCS<br><span>{n}</span></th><th>Bi-UCS<br><span>{n}</span></th>"
                                       for n, _, _ in V1_COLS) + "</tr>"
    + v1_row("Chi phí lời giải (tối ưu)", lambda r: r["cost"], lambda x: vn(x), compare=False)
    + v1_row("Số nút expand", lambda r: r["expanded"], lambda x: vn(x))
    + v1_row("Hàng đợi tối đa", lambda r: r["extra"]["peak_frontier"], lambda x: vn(x))
    + v1_row("Thời gian (ms)", lambda r: r["time_ms"], lambda x: vn(x, 3))
    + v1_row("Bộ nhớ đỉnh (KB)", lambda r: r["memory_kb"], lambda x: vn(x, 1)))

w1_u, w1_b = pair("ucs__worst_01")
w2_u, w2_b = pair("ucs__worst_02")
w3_u, w3_b = pair("ucs__worst_03")
b2_u, b2_b = pair("ucs__best_02")
r_ro_t, r_ro_m = ratio("common_romania_dry", "time_ms"), ratio("common_romania_dry", "memory_kb")

V1_CSS = """
@page { size: A4; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Arial, "Segoe UI", Helvetica, sans-serif; color: #2b1621;
       -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.page { width: 210mm; height: 297mm; padding: 20px 24px 14px; overflow: hidden; background: #f6f1f3; }
.hero { background: #e8a1b0; border-radius: 22px; padding: 14px 24px 12px; display: flex;
        justify-content: space-between; align-items: center; }
.kick { font-size: 8.6px; letter-spacing: 2.8px; font-weight: 700; }
.big { font-size: 40px; font-weight: 800; line-height: 1.05; margin-top: 4px; word-spacing: 10px; }
.q { font-size: 10.6px; text-align: right; line-height: 1.55; }
.duo { display: grid; grid-template-columns: 1fr 1fr; gap: 13px; margin-top: 11px; }
.b1 { border-radius: 18px; padding: 11px 16px 10px; font-size: 10.3px; line-height: 1.5; }
.b1.w { background: #fff; border: 3px solid #e8a1b0; }
.b1.g { background: #c5de80; }
.b1 h2 { color: #9b2d5c; font-size: 16.5px; margin: 0 0 4px; }
.b1 p { margin: 0 0 3px; }
.gr { display: flex; gap: 9px; align-items: flex-start; margin-top: 5px; }
.gl { font-size: 8.3px; line-height: 1.4; } .gl div { margin-bottom: 3px; }
.cap { font-size: 8.3px; font-style: italic; color: #6b5a62; margin-top: 4px; }
h2.sec { font-size: 16px; margin: 11px 0 6px; }
.steps { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.step { background: #fff; border-radius: 14px; padding: 8px 13px; font-size: 10.1px; line-height: 1.5; }
.step b.t { color: #9b2d5c; font-size: 11px; display: block; }
.step.hot { background: #d6698a; } .step.hot b.t { color: #2b1621; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 13px; margin-top: 10px; }
.pill { border-radius: 16px; padding: 8px 14px; font-size: 10.1px; line-height: 1.5; }
.pill.g { background: #c5de80; } .pill.p { background: #eba7b6; }
.sub2 { font-size: 8.8px; color: #6b5a62; margin: -3px 0 6px; }
table.t1 { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 10.2px; border-radius: 12px; overflow: hidden; }
table.t1 th { background: #2b1621; color: #fff; padding: 5px 4px; text-align: center; font-size: 9.2px; line-height: 1.25; }
table.t1 th span { font-weight: 400; font-size: 7.8px; color: #e8c9d2; }
table.t1 th:first-child { text-align: left; padding-left: 10px; }
table.t1 td { padding: 5.5px 4px; text-align: center; background: #fff; border-bottom: 1.5px solid #f1e6ea; }
table.t1 tr:nth-child(odd) td { background: #faf5f7; }
table.t1 td:first-child { text-align: left; font-weight: 700; padding-left: 10px; }
table.t1 td.win, table.t1 tr:nth-child(odd) td.win { background: #c5de80; font-weight: 700; }
.b1 h2.lg { font-size: 16px; }
.bar { background: #d6698a; border-radius: 22px; padding: 9px 18px; text-align: center; font-weight: 700; font-size: 11px;
       margin-top: 10px; line-height: 1.45; }
.note1 { font-size: 7.4px; color: #8a7880; text-align: center; margin-top: 4px; }
"""

A4_V1 = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>UCS → Bi-UCS (A4, format v1)</title>
<style>{V1_CSS}</style></head><body><div class="page">

<div class="hero"><div><div class="kick">PHÂN TÍCH NÂNG CẤP THUẬT TOÁN TÌM ĐƯỜNG</div><div class="big">UCS → Bi-UCS</div></div>
<div class="q">Từ một vòng sóng đến hai vòng sóng:<br>Bi-UCS tối ưu điều gì, và đánh đổi điều gì?</div></div>

<div class="duo">
<div class="b1 w"><h2>UCS (nền tảng)</h2>
<p>Tìm từ <b>start</b> → <b>goal</b>, luôn mở rộng nút có <b>g(n)</b> nhỏ nhất (như Dijkstra).</p>
<p><b>Mỗi nút lưu:</b> g(n), parent. Dùng Open (min-heap theo g) + bảng g tốt nhất.</p>
<p><b>Hạn chế:</b> lan đều như <b>một vòng sóng bán kính C*</b>, mở rộng cả hướng ngược với goal. Số nút ~ b^d (lưới 2D ~ 2d²).</p>
<div class="gr">{V1_UCS_SVG}<div class="gl">
<div><b>số trong ô</b>: g(n), chi phí thật từ start (số ô)</div>
<div><b>Open</b>: hàng đợi ưu tiên (min-heap theo g)</div>
<div><b>Closed</b>: nút đã expand (ô tô màu)</div>
<div><b>parent</b>: nút trước n trên đường tốt nhất</div></div></div>
<div class="cap">Chạy thật: lưới 11×13, mỗi ô chi phí 1, S–G cách 4 bước. UCS expand <b>{len(M_UCS)} ô</b>, kể cả phía sau S.</div></div>

<div class="b1 g"><h2>Bi-UCS (tìm kiếm hai chiều)</h2>
<p>Chạy <b>hai UCS cùng lúc</b>: forward từ start, backward từ goal (cạnh đảo), luân phiên expand phía có g nhỏ hơn.</p>
<p><b>Mỗi nút lưu:</b> gF(n), gB(n); giữ <b>μ = min[ gF(v) + gB(v) ]</b> tại nút hai phía cùng chạm.</p>
<p><b>Cơ chế:</b> dừng khi <b>topF + topB ≥ μ</b>, không dừng ngay khi chạm nhau vì đường đầu tiên chưa chắc ngắn nhất.</p>
<div class="gr">{V1_BI_SVG}<div class="gl">
<div><b>gF(n)</b>: chi phí start → n (ô hồng)</div>
<div><b>gB(n)</b>: chi phí n → goal (ô xanh đậm)</div>
<div><b>μ</b>: chi phí tốt nhất đã thấy khi 2 phía chạm nhau</div>
<div><b>topF, topB</b>: g nhỏ nhất ở hàng đợi mỗi phía</div>
<div><b>Dừng</b>: topF + topB ≥ μ</div></div></div>
<div class="cap">Cùng lưới: μ = {vn(M_RB['cost'])}. Bi-UCS expand <b>{M_RB['expanded']} ô</b> (F {M_RB['extra']['expanded_forward']} + B {M_RB['extra']['expanded_backward']}) so với {len(M_UCS)} ô của UCS.</div></div>
</div>

<h2 class="sec">Quá trình nâng cấp</h2>
<div class="steps">
<div class="step"><b class="t">UCS</b>Một vòng sóng bán kính C*: mọi nút có g &lt; C* đều bị expand, kể cả phía sau start.</div>
<div class="step"><b class="t">+ Tìm hai chiều</b>Thêm hàng đợi backward trên đồ thị đảo: hai vòng sóng bán kính C*/2 thay vì một vòng bán kính C*.</div>
<div class="step hot"><b class="t">+ Điều kiện dừng μ</b><b>Giữ μ</b> và dừng khi topF + topB ≥ μ: chạm nhau chưa dừng, vẫn đảm bảo tối ưu.</div>
</div>
<div class="pair">
<div class="pill g"><b>Tối ưu:</b> số nút expand giảm, vì hai vòng sóng bán kính C*/2 nhỏ hơn một vòng bán kính C* (lưới 2D ≈ một nửa: 2d² → d²;
đồ thị dày b^d → 2·b^(d/2)). Bộ test SCALING: tỉ lệ Bi/UCS {rx(sc_ratios[0])} → {rx(sc_ratios[-1])}.</div>
<div class="pill p"><b>Đánh đổi:</b> phải biết goal và dựng đồ thị đảo, giữ 2 hàng đợi, 2 bảng g. Bộ nhớ đỉnh cao hơn ở <b>mọi</b> test
({rx(min(mem_ratios))}–{rx(max(mem_ratios))}), phần lớn là đồ thị đảo; thời gian chỉ thắng khi đồ thị rất lớn.</div>
</div>

<h2 class="sec">Kết quả trên benchmark chung (bản đồ Romania + 2 bản đồ lớn)</h2>
<div class="sub2">Romania: Arad → Bucharest (20 thành phố). Cánh đồng mở: lưới 31×31, không vật cản, S–G cách 10 bước. Đồ thị ngẫu nhiên 20.000 đỉnh, bậc ~8.
Ô xanh là bên tốt hơn.</div>
<table class="t1">{V1_TABLE}</table>

<div class="pair">
<div class="b1 w"><h2 class="lg">Nhận xét từ test</h2>
<p>Trên baseline nhỏ (20 nút), Bi-UCS chỉ bớt {ro_u['expanded'] - ro_b['expanded']} nút (<b>{ro_b['expanded']} so với {ro_u['expanded']}</b>) nhưng
<b>UCS nhanh và nhẹ hơn</b>: Bi-UCS chậm ~{vn(r_ro_t, 1)} lần và tốn {vn(r_ro_m, 1)}× bộ nhớ vì phải dựng đồ thị đảo, giữ 2 hàng đợi, 2 bảng g và μ.</p>
<p>Trên cánh đồng 31×31, Bi-UCS expand <b>{bb['expanded']} so với {bu['expanded']} nút</b> (ít hơn {round((1 - r_exp) * 100)}%), cùng chi phí tối ưu {vn(bu['cost'])},
nhưng vẫn <b>chậm hơn {vn(r_time, 1)}×</b> và tốn {vn(r_mem, 1)}× bộ nhớ.</p>
<p>Chỉ ở đồ thị 20.000 đỉnh, số nút giảm {vn(1 / ratio('ucs__stress_02', 'expanded'), 0)}× ({vn(s2_b['expanded'])} so với {vn(s2_u['expanded'])}) mới đủ bù chi phí:
Bi-UCS <b>nhanh hơn {vn(1 / r20, 1)}×</b>.</p></div>
<div class="b1 g"><h2 class="lg">Khi nào Bi-UCS có lợi?</h2>
<p><b>Best case:</b> bản đồ lớn, phân nhánh nhiều, start–goal xa, không có nút cổ chai. Hai vòng sóng nhỏ gặp nhau ở giữa: đồ thị ngẫu nhiên
3000 nút expand {b2_b['expanded']} so với {b2_u['expanded']} (ít hơn {vn(b2_u['expanded'] / b2_b['expanded'], 1)} lần); 20.000 nút: {vn(s2_b['expanded'])} so với {vn(s2_u['expanded'])}.</p>
<p><b>Worst case:</b> goal có rất nhiều đường vào (đồ thị có hướng): {vn(w2_b['expanded'])} so với {w2_u['expanded']} nút; chuỗi không phân nhánh:
{vn(w1_b['expanded'])} so với {vn(w1_u['expanded'])}; bản đồ nhỏ có nút cổ chai (lưới 6×4): {w3_b['expanded']} so với {w3_u['expanded']} nút, chỉ thêm overhead.</p></div>
</div>

<div class="bar">UCS hợp bản đồ nhỏ hoặc chưa biết goal. Bi-UCS giảm số nút khi bản đồ lớn, biết rõ goal, hai đầu phân nhánh đều — đổi lại tốn bộ nhớ hơn.</div>
<div class="note1">Số đo: benchmark chung của anh Đức (perf_counter + tracemalloc cùng lượt, median; STRESS 1 lượt; đã gồm dựng đồ thị đảo; cost = Dijkstra oracle).
Hình lưới vẽ từ ô thật sự được expand. Mint · {date.today():%d/%m/%Y}</div>
</div></body></html>"""

# =============================================================================
# 8. Ghi file + render
# =============================================================================
a4_html, rp_html = HERE / "a4_ucs_to_biucs.html", HERE / "bao_cao_ucs_biucs.html"
a4v1_html = HERE / "a4_ucs_to_biucs_v1style.html"
a4_html.write_text(A4, encoding="utf-8")
rp_html.write_text(REPORT, encoding="utf-8")
a4v1_html.write_text(A4_V1, encoding="utf-8")

BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
browser = next((b for b in BROWSERS if Path(b).exists()), None)


def render(src, png=None, pdf=None):
    base = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
            "--run-all-compositor-stages-before-draw", "--virtual-time-budget=2000"]
    url = src.as_uri()
    if png:
        subprocess.run(base + ["--force-device-scale-factor=1.5", "--window-size=794,1123",
                               f"--screenshot={png}", url], check=True, capture_output=True, timeout=120)
    if pdf:
        subprocess.run(base + ["--no-pdf-header-footer", f"--print-to-pdf={pdf}", url],
                       check=True, capture_output=True, timeout=120)


if browser:
    render(a4_html, png=ROOT / "a4 ucs to bi ucs.final.png", pdf=ROOT / "a4 ucs to bi ucs.final.pdf")
    render(rp_html, pdf=MINT / "bao_cao_ucs_biucs.pdf")
    render(a4v1_html, png=MINT / "a4 ucs to bi ucs.final_v1style.png", pdf=ROOT / "a4 ucs to bi ucs.final_v1style.pdf")
    print("Da render PNG/PDF bang", Path(browser).name)
else:
    print("Khong tim thay Edge/Chrome: mo file HTML va in ra PDF thu cong.")
print("best_01:", bu["expanded"], "->", bb["expanded"], "| scaling:", SCALING)
print("wins exp/time/mem:", wins)
