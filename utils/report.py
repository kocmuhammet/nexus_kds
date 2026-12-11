"""Rapor üretimi: haritalar ve grafikler (matplotlib, PNG) + Excel (.xlsx) + Word (.docx).

Görseller beyaz zeminlidir (yazdırmaya uygun). Hiçbir ağ bağlantısı gerekmez; harita altlığı yerine
koordinat düzlemi üzerinde rota, durak ve etiketler çizilir.
"""
from __future__ import annotations

import io
import math
import re
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

TEAL, BLUE, AMBER, RED, PURPLE, CYAN = "#00A67C", "#2F7FC1", "#E69A00", "#D93A3A", "#7A4FD1", "#17A2B8"
PALETTE = [TEAL, BLUE, AMBER, RED, PURPLE, CYAN]
INK, GRID = "#1F2933", "#D9DEE4"


def _png(fig, face="white") -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=170, bbox_inches="tight", facecolor=face)
    plt.close(fig)
    return buf.getvalue()


def _style(ax, title=None, xlabel=None, ylabel=None):
    ax.set_facecolor("white")
    ax.grid(True, color=GRID, lw=0.7, alpha=0.9)
    for sp in ax.spines.values():
        sp.set_color(GRID)
    ax.tick_params(colors=INK, labelsize=8)
    if title:
        ax.set_title(title, color=INK, fontsize=11, fontweight="bold", loc="left")
    if xlabel:
        ax.set_xlabel(xlabel, color=INK, fontsize=9)
    if ylabel:
        ax.set_ylabel(ylabel, color=INK, fontsize=9)


# ------------------------------------------------------------------------------ HARİTA
TILE_URL = "https://basemaps.cartocdn.com/{style}/{z}/{x}/{y}@2x.png"
ATTRIBUTION = "Harita altlığı: © OpenStreetMap katkıda bulunanlar, © CARTO"


def _merc01(lat, lon):
    """Web Mercator, 0-1 aralığında normalize (x: batıdan doğuya, y: kuzeyden güneye)."""
    lat = np.clip(np.asarray(lat, float), -85.05, 85.05)
    lon = np.asarray(lon, float)
    x = (lon + 180.0) / 360.0
    y = (1.0 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2.0
    return x, y


def _fetch_basemap(lat_min, lat_max, lon_min, lon_max, style="light_all", max_tiles=16, timeout=6):
    """Verilen kutuyu kaplayan CARTO karolarını indirip birleştirir. Başarısızsa None (çizim altlıksız devam eder)."""
    try:
        import requests
        from concurrent.futures import ThreadPoolExecutor
        from PIL import Image
    except ImportError:
        return None
    xa, ya = _merc01(lat_max, lon_min)   # sol-üst
    xb, yb = _merc01(lat_min, lon_max)   # sağ-alt
    xa, ya, xb, yb = float(xa), float(ya), float(xb), float(yb)
    z = 3
    for zz in range(15, 2, -1):
        n = 2 ** zz
        x0, x1 = int(xa * n), int(xb * n)
        y0, y1 = int(ya * n), int(yb * n)
        if (x1 - x0 + 1) * (y1 - y0 + 1) <= max_tiles:
            z = zz
            break
    n = 2 ** z
    x0, x1 = max(int(xa * n), 0), min(int(xb * n), n - 1)
    y0, y1 = max(int(ya * n), 0), min(int(yb * n), n - 1)
    jobs = [(tx, ty) for ty in range(y0, y1 + 1) for tx in range(x0, x1 + 1)]

    def get(job):
        tx, ty = job
        url = TILE_URL.format(style=style, z=z, x=tx, y=ty)
        try:
            r = requests.get(url, headers={"User-Agent": "NexusKDS-Akademik/2.0 (ders projesi)"}, timeout=timeout)
            r.raise_for_status()
            return Image.open(io.BytesIO(r.content)).convert("RGB")
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=8) as ex:
        tiles = list(ex.map(get, jobs))
    if not any(t is not None for t in tiles):
        return None
    ts = next(t.size[0] for t in tiles if t is not None)
    canvas = Image.new("RGB", ((x1 - x0 + 1) * ts, (y1 - y0 + 1) * ts), (238, 240, 243))
    for (tx, ty), t in zip(jobs, tiles):
        if t is not None:
            canvas.paste(t.resize((ts, ts)), ((tx - x0) * ts, (ty - y0) * ts))
    extent = (x0 / n, (x1 + 1) / n, (y1 + 1) / n, y0 / n)   # sol, sağ, alt, üst (normalize Mercator)
    return {"img": np.asarray(canvas), "extent": extent, "zoom": z}


_DARK_MAP = {TEAL: "#00C896", AMBER: "#FFB020", RED: "#FF4B4B", BLUE: "#3498DB", PURPLE: "#A66CFF", CYAN: "#2ED3E6",
             "#D93A3A": "#FF4B4B", "#2F7FC1": "#3498DB", "#00A67C": "#00C896", "#7A4FD1": "#A66CFF",
             "#E69A00": "#FFB020", "#17A2B8": "#2ED3E6", "#D6498F": "#FF7AB6", "#7BA300": "#B5E61D",
             "#1F2933": "#FFFFFF"}


def map_png(title, paths=(), points=(), arcs=(), legend=(), label_points=True, basemap=True, theme="dark") -> bytes:
    """paths : [{coords:[(lat,lon)...], color, lw, ls, alpha}]
    points: [{lat, lon, label, color, size}]
    arcs  : [{src:(lat,lon), dst:(lat,lon), color, lw}]
    legend: [(renk, açıklama)]
    basemap=True: internet varsa gerçek harita altlığı (CARTO) kullanılır; yoksa koordinat düzlemine çizilir.
    theme="dark": uygulamadaki koyu harita görünümü; "light": yazdırma dostu açık görünüm."""
    dark = theme == "dark"
    bg, fg = ("#0E1117", "#E0E6ED") if dark else ("white", INK)
    col = (lambda c: _DARK_MAP.get(c, c)) if dark else (lambda c: c)

    all_lat = [c[0] for p in paths for c in p["coords"]] + [q["lat"] for q in points] + \
        [a[k][0] for a in arcs for k in ("src", "dst")]
    all_lon = [c[1] for p in paths for c in p["coords"]] + [q["lon"] for q in points] + \
        [a[k][1] for a in arcs for k in ("src", "dst")]

    tiles = None
    if basemap and all_lat:
        pad_lat = max((max(all_lat) - min(all_lat)) * 0.14, 0.012)
        pad_lon = max((max(all_lon) - min(all_lon)) * 0.14, 0.012)
        tiles = _fetch_basemap(min(all_lat) - pad_lat, max(all_lat) + pad_lat,
                               min(all_lon) - pad_lon, max(all_lon) + pad_lon,
                               style="dark_all" if dark else "light_all")

    if tiles:
        def proj(la, lo):
            return _merc01(la, lo)
    else:
        def proj(la, lo):
            return np.asarray(lo, float), np.asarray(la, float)

    if all_lat:
        px, py = proj(all_lat, all_lon)
        spx, spy = float(px.max() - px.min()), float(py.max() - py.min())
        if tiles:
            ratio = (spx + 1e-9) / (spy + 1e-9)
        else:
            ratio = (spx + 0.02) * math.cos(math.radians(float(np.mean(all_lat)))) / (spy + 0.02)
    else:
        ratio = 1.4
    fig, ax = plt.subplots(figsize=(float(np.clip(5.6 * ratio + 1.6, 5.2, 9.5)), 5.6))
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    if tiles:
        ax.imshow(tiles["img"], extent=tiles["extent"], zorder=0, interpolation="bilinear")

    for p in paths:
        c = np.array(p["coords"], float)
        x, y = proj(c[:, 0], c[:, 1])
        ax.plot(x, y, color=col(p.get("color", TEAL)), lw=p.get("lw", 2.2) + (0.8 if dark else 0),
                ls=p.get("ls", "-"), alpha=p.get("alpha", 0.95), zorder=2, solid_capstyle="round")
    for a in arcs:
        (xs, ys), (xd, yd) = proj(a["src"][0], a["src"][1]), proj(a["dst"][0], a["dst"][1])
        ax.annotate("", xy=(float(xd), float(yd)), xytext=(float(xs), float(ys)),
                    arrowprops=dict(arrowstyle="-|>", color=col(a.get("color", TEAL)), lw=a.get("lw", 2),
                                    connectionstyle="arc3,rad=0.12", alpha=0.95), zorder=2)
    for q in points:
        x, y = proj(q["lat"], q["lon"])
        ax.scatter(float(x), float(y), s=q.get("size", 70) * (1.15 if dark else 1), color=col(q.get("color", AMBER)),
                   edgecolor="white", linewidth=1.6 if dark else 1.2, zorder=4)
        if label_points and q.get("label"):
            ax.annotate(q["label"], (float(x), float(y)), xytext=(0, 11) if dark else (6, 6),
                        textcoords="offset points", ha="center" if dark else "left", fontsize=8, color=fg, zorder=5,
                        bbox=dict(boxstyle="round,pad=0.2", fc=bg, ec="none", alpha=0.82))

    if all_lat:
        px, py = proj(all_lat, all_lon)
        pad_x = max((px.max() - px.min()) * 0.14, 1e-6 if tiles else 0.012)
        pad_y = max((py.max() - py.min()) * 0.14, 1e-6 if tiles else 0.012)
        ax.set_xlim(px.min() - pad_x, px.max() + pad_x)
        if tiles:
            ax.set_ylim(py.max() + pad_y, py.min() - pad_y)   # y güneye doğru artar
            ax.set_aspect("equal")
        else:
            ax.set_ylim(py.min() - pad_y, py.max() + pad_y)
            ax.set_aspect(1.0 / max(math.cos(math.radians(float(np.mean(all_lat)))), 0.2))

    if tiles:
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_color("#2A2F3A" if dark else GRID)
        ax.set_title(title, color=fg, fontsize=11, fontweight="bold", loc="left")
        note = ATTRIBUTION
    else:
        _style(ax, title, "Boylam", "Enlem")
        if dark:
            ax.grid(True, color="#2A2F3A", lw=0.7)
            ax.set_title(title, color=fg, fontsize=11, fontweight="bold", loc="left")
            ax.tick_params(colors=fg, labelsize=8)
            ax.xaxis.label.set_color(fg)
            ax.yaxis.label.set_color(fg)
            for sp in ax.spines.values():
                sp.set_color("#2A2F3A")
        note = "Koordinat düzlemi (harita altlığı yok)"
    if legend:
        from matplotlib.lines import Line2D
        lg = ax.legend(handles=[Line2D([0], [0], marker="o", color="none", markerfacecolor=col(c), markeredgecolor="white",
                                       markersize=9, label=t) for c, t in legend],
                       loc="best", fontsize=8, frameon=True, facecolor=bg, edgecolor="#2A2F3A" if dark else GRID)
        for t in lg.get_texts():
            t.set_color(fg)
    ax.text(0.995, 0.01, note, transform=ax.transAxes, ha="right", va="bottom", fontsize=6.5,
            color="#C7CED8" if dark else "#4B5563", bbox=dict(fc=bg, ec="none", alpha=0.7, pad=1.5))
    return _png(fig, face=bg)


# ------------------------------------------------------------------------------ GRAFİKLER
def bar_png(title, names, values, xlabel="", fmt="{:.3f}", highlight_first=True, nan_label="Elendi") -> bytes:
    v = np.asarray(values, float)
    order = np.argsort(-np.nan_to_num(v, nan=-1.0))
    fig, ax = plt.subplots(figsize=(7.6, max(2.2, 0.55 * len(names) + 1.0)))
    ys = np.arange(len(order))[::-1]
    for y, i in zip(ys, order):
        if np.isnan(v[i]):
            ax.barh(y, 0.0, color=GRID)
            ax.text(0.01, y, nan_label, va="center", fontsize=8, color="#7B8794")
        else:
            ax.barh(y, v[i], color=TEAL if (highlight_first and i == order[0]) else BLUE, alpha=0.9)
            ax.text(v[i], y, " " + fmt.format(v[i]), va="center", fontsize=8, color=INK)
    ax.set_yticks(ys)
    ax.set_yticklabels([names[i] for i in order], fontsize=8)
    top = np.nanmax(v) if np.any(~np.isnan(v)) else 1.0
    ax.set_xlim(0, top * 1.18 if top > 0 else 1)
    _style(ax, title, xlabel)
    ax.grid(axis="y", visible=False)
    return _png(fig)


def grouped_bar_png(title, categories, series: dict, ylabel="", stacked=False) -> bytes:
    fig, ax = plt.subplots(figsize=(8.0, 4.0))
    x = np.arange(len(categories))
    n = max(len(series), 1)
    w = 0.8 / (1 if stacked else n)
    bottom = np.zeros(len(categories))
    for k, (name, vals) in enumerate(series.items()):
        vals = np.nan_to_num(np.asarray(vals, float))
        if stacked:
            ax.bar(x, vals, w, bottom=bottom, label=name, color=PALETTE[k % len(PALETTE)])
            bottom += vals
        else:
            ax.bar(x - 0.4 + w * (k + 0.5), vals, w, label=name, color=PALETTE[k % len(PALETTE)])
    ax.set_xticks(x)
    ax.set_xticklabels(categories, fontsize=8)
    _style(ax, title, None, ylabel)
    ax.legend(fontsize=8, frameon=False)
    return _png(fig)


def lines_png(title, series, xlabel="", ylabel="", hline=None, hline_label="", spans=()) -> bytes:
    """series: [{name, x, y, color, lw, ls}]; spans: [(x0, x1)] gölgeli bantlar."""
    fig, ax = plt.subplots(figsize=(8.4, 4.4))
    for k, s in enumerate(series):
        ax.plot(s["x"], s["y"], label=s["name"], color=s.get("color", PALETTE[k % len(PALETTE)]),
                lw=s.get("lw", 2.2), ls=s.get("ls", "-"))
    for x0, x1 in spans:
        ax.axvspan(x0, x1, color=AMBER, alpha=0.13, lw=0)
    if hline is not None:
        ax.axhline(hline, color=RED, ls="--", lw=1.4)
        ax.text(ax.get_xlim()[1], hline, f" {hline_label}", color=RED, fontsize=8, va="bottom", ha="right")
    _style(ax, title, xlabel, ylabel)
    ax.legend(fontsize=8, frameon=False)
    return _png(fig)


def dual_line_png(title, x, y1, y2, label1, label2, xlabel="", vline=None, vline_label="") -> bytes:
    fig, ax = plt.subplots(figsize=(7.6, 4.0))
    ax.plot(x, y1, color=BLUE, lw=2.4, marker="o", label=label1)
    ax.set_ylabel(label1, color=BLUE, fontsize=9)
    ax2 = ax.twinx()
    ax2.plot(x, y2, color=TEAL, lw=2.4, marker="o", label=label2)
    ax2.set_ylabel(label2, color=TEAL, fontsize=9)
    if vline is not None:
        ax.axvline(vline, color=AMBER, ls="--", lw=1.4)
        ax.text(vline, ax.get_ylim()[1], f" {vline_label}", color=AMBER, fontsize=8, va="top")
    _style(ax, title, xlabel)
    return _png(fig)


def radar_png(title, names, criteria, util) -> bytes:
    cats = list(criteria)
    ang = np.linspace(0, 2 * np.pi, len(cats), endpoint=False).tolist()
    ang += ang[:1]
    fig = plt.figure(figsize=(5.6, 5.0))
    ax = fig.add_subplot(111, polar=True)
    for i, n in enumerate(names):
        if np.isnan(util[i]).any():
            continue
        vals = list(util[i]) + [util[i][0]]
        ax.plot(ang, vals, color=PALETTE[i % len(PALETTE)], lw=2, label=n)
        ax.fill(ang, vals, color=PALETTE[i % len(PALETTE)], alpha=0.18)
    ax.set_xticks(ang[:-1])
    ax.set_xticklabels(cats, fontsize=8, color=INK)
    ax.set_ylim(0, 1)
    ax.set_yticklabels([])
    ax.grid(color=GRID)
    ax.set_title(title, color=INK, fontsize=11, fontweight="bold", loc="left", pad=16)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.06), fontsize=8, frameon=False, ncol=2)
    return _png(fig)


# ------------------------------------------------------------------------------ EXCEL
def _safe_sheet(name, used):
    base = re.sub(r"[\\/*?:\[\]]", "-", name)[:31] or "Sayfa"
    out, i = base, 2
    while out in used:
        out = f"{base[:28]}_{i}"
        i += 1
    used.add(out)
    return out


def build_excel(title, subtitle, kpis, tables: dict, images, notes=()) -> bytes:
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    used: set[str] = set()
    head_fill = PatternFill("solid", fgColor="00A67C")
    head_font = Font(bold=True, color="FFFFFF")

    ws = wb.active
    ws.title = _safe_sheet("Özet", used)
    ws["A1"] = title
    ws["A1"].font = Font(size=16, bold=True, color="1F2933")
    ws["A2"] = subtitle
    ws["A3"] = f"Oluşturulma: {datetime.now():%d.%m.%Y %H:%M} · Nexus KDS"
    ws["A3"].font = Font(italic=True, color="7B8794")
    r = 5
    ws.cell(r, 1, "Gösterge").font = head_font
    ws.cell(r, 2, "Değer").font = head_font
    ws.cell(r, 1).fill = head_fill
    ws.cell(r, 2).fill = head_fill
    for lab, val in kpis:
        r += 1
        ws.cell(r, 1, lab)
        ws.cell(r, 2, str(val))
    if notes:
        r += 2
        ws.cell(r, 1, "Varsayımlar ve notlar").font = Font(bold=True)
        for n in notes:
            r += 1
            ws.cell(r, 1, "• " + n).alignment = Alignment(wrap_text=False)
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 46

    for name, df in tables.items():
        sh = wb.create_sheet(_safe_sheet(name, used))
        df = df.copy()
        for j, col in enumerate(df.columns, start=1):
            c = sh.cell(1, j, str(col))
            c.fill, c.font = head_fill, head_font
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for i, row in enumerate(df.itertuples(index=False), start=2):
            for j, v in enumerate(row, start=1):
                if isinstance(v, (np.floating, float)):
                    v = None if (isinstance(v, float) and math.isnan(v)) or (isinstance(v, np.floating) and np.isnan(v)) else float(v)
                elif isinstance(v, np.integer):
                    v = int(v)
                elif isinstance(v, (list, tuple, dict, np.ndarray)):
                    v = str(v)
                sh.cell(i, j, v)
        for j, col in enumerate(df.columns, start=1):
            width = max([len(str(col))] + [len(str(x)) for x in df.iloc[:200, j - 1].tolist()]) + 2
            sh.column_dimensions[get_column_letter(j)].width = min(max(width, 10), 48)
        sh.freeze_panes = "A2"

    if images:
        sh = wb.create_sheet(_safe_sheet("Harita ve Grafikler", used))
        sh.column_dimensions["A"].width = 120
        row = 1
        for caption, png in images:
            sh.cell(row, 1, caption).font = Font(bold=True, size=12)
            img = XLImage(io.BytesIO(png))
            ratio = 820 / img.width
            img.width, img.height = 820, int(img.height * ratio)
            sh.add_image(img, f"A{row + 1}")
            row += int(img.height / 20) + 4
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------------------ WORD
def build_word(title, subtitle, kpis, tables: dict, images, notes=()) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(1.8)
    sec.top_margin = sec.bottom_margin = Cm(1.8)
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10.5)

    h = doc.add_heading(title, 0)
    for run in h.runs:
        run.font.color.rgb = RGBColor(0x00, 0x7A, 0x5E)
    p = doc.add_paragraph(subtitle)
    p.runs[0].italic = True
    meta = doc.add_paragraph(f"Oluşturulma: {datetime.now():%d.%m.%Y %H:%M} · Nexus Karar Destek Sistemi")
    meta.runs[0].font.size = Pt(9)
    meta.runs[0].font.color.rgb = RGBColor(0x7B, 0x87, 0x94)

    doc.add_heading("Özet göstergeler", 1)
    t = doc.add_table(rows=1, cols=2)
    t.style = "Light Grid Accent 1"
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Gösterge", "Değer"
    for lab, val in kpis:
        cells = t.add_row().cells
        cells[0].text, cells[1].text = str(lab), str(val)

    if images:
        doc.add_heading("Harita ve grafikler", 1)
        for caption, png in images:
            doc.add_picture(io.BytesIO(png), width=Cm(15.5))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp = doc.add_paragraph(caption)
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp.runs[0].italic = True
            cp.runs[0].font.size = Pt(9)

    if tables:
        doc.add_heading("Ayrıntılı tablolar", 1)
        for name, df in tables.items():
            doc.add_heading(name, 2)
            if df.empty:
                doc.add_paragraph("Veri yok.")
                continue
            shown = df.head(40)
            tb = doc.add_table(rows=1, cols=len(shown.columns))
            tb.style = "Light Grid Accent 1"
            size = Pt(9) if len(shown.columns) <= 6 else Pt(7.5)
            for j, col in enumerate(shown.columns):
                cell = tb.rows[0].cells[j]
                cell.text = str(col)
                for run in cell.paragraphs[0].runs:
                    run.bold = True
                    run.font.size = size
            for row in shown.itertuples(index=False):
                cells = tb.add_row().cells
                for j, v in enumerate(row):
                    if isinstance(v, (float, np.floating)):
                        txt = "—" if np.isnan(v) else (f"{v:.3f}" if abs(v) < 10 else f"{v:,.0f}".replace(",", "."))
                    else:
                        txt = str(v)
                    cells[j].text = txt
                    for run in cells[j].paragraphs[0].runs:
                        run.font.size = size
            if len(df) > 40:
                doc.add_paragraph(f"(İlk 40 satır gösterildi; toplam {len(df)} satır. Tamamı Excel dosyasındadır.)")

    if notes:
        doc.add_heading("Varsayımlar ve notlar", 1)
        for n in notes:
            doc.add_paragraph(n, style="List Bullet")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
from utils.firebase_sync import publish_report_to_mobile

if st.button("Raporu ve Metrikleri Saha Mobilde Yayınla", type="primary"):
    doc_id = publish_report_to_mobile(
        module_key="soguk_zincir",
        title="İzmir - Muğla Aşı Sevkiyatı Termal Analizi",
        target_role="soguk_zincir_soforu",
        region="Ege Bölgesi",
        metrics={
            "Hedef Sıcaklık": "2.0°C - 8.0°C",
            "Termal Risk Skoru": "%14 (Düşük)",
            "Tahmini Süre": "3 sa 20 dk",
            "Kritik Uyarı": "Bozulma eşiği 45 dk toleranslı"
        },
        field_note="Menteşe depo teslimatında soğutucu ünite 4°C sabit tutulmalı."
    )
    st.success(f"Metrikler sahadaki mobil cihazlara anında iletildi! (ID: {doc_id})")