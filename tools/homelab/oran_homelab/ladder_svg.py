"""Draws one UE of an attach ladder document (see ladder.py) as a standalone SVG sequence diagram.

The SVG has no scripts and escapes every string, so it is safe to show from an <img> in the dashboard or to open directly.
Colours follow the viewer's light/dark preference. Standard library only.
"""

from html import escape

LANE_X0, LANE_DX, TOP, ROW = 90, 170, 56, 24
LAYER_COLOUR = {"NGAP": "#2557b8", "F1AP": "#7a3db8", "E1AP": "#1a7f7a", "MAC": "#8a6d00", "RRC": "#4b5563", "NOTE": "#a15c00", "CORE": "#a15c00"}
STYLE = """
.bg{fill:#fff}.fg{fill:#1d2433}.mut{fill:#5b6577}.line{stroke:#9aa4b5}.bad{fill:#b42318;stroke:#b42318}.ok{fill:#1a7f4b}
@media (prefers-color-scheme:dark){.bg{fill:#12161d}.fg{fill:#e6e9ef}.mut{fill:#9aa4b5}.line{stroke:#5b6577}.bad{fill:#f2766b;stroke:#f2766b}.ok{fill:#4cc38a}}
text{font:12px ui-monospace,Menlo,monospace}.hd{font:600 13px system-ui,sans-serif}
"""


def _x(lanes: list[str], lane: str) -> int:
    return LANE_X0 + LANE_DX * (lanes.index(lane) if lane in lanes else 0)


def render_ue(doc: dict, ue: dict, max_rows: int = 220) -> str:
    lanes = doc["lanes"]
    events = ue["events"][:max_rows]
    width = LANE_X0 * 2 + LANE_DX * (len(lanes) - 1)
    foot = 70 + 16 * len(ue.get("why", [])) if ue["outcome"] == "failed" else 40
    height = TOP + ROW * len(events) + foot
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(ue["name"])} attach ladder">',
         f"<style>{STYLE}</style>", f'<rect class="bg" width="{width}" height="{height}"/>']
    o.append(f'<text class="hd fg" x="12" y="20">{escape(ue["name"])}: {escape(ue["outcome"])}</text>')
    for lane in lanes:
        x = _x(lanes, lane)
        o.append(f'<text class="hd fg" x="{x}" y="42" text-anchor="middle">{escape(lane)}</text>')
        o.append(f'<line class="line" x1="{x}" y1="{TOP - 4}" x2="{x}" y2="{height - foot + 8}" stroke-dasharray="3 4"/>')
    o.append('<defs><marker id="a" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="context-stroke"/></marker></defs>')
    for i, e in enumerate(events):
        y = TOP + ROW * i + 14
        col = LAYER_COLOUR.get(e["layer"], "#4b5563")
        failing = ue.get("fail_at") == i
        label = e["label"] if e["layer"] in ("NOTE", "CORE") else f'{e["layer"]} {e["label"]}'
        label = label[:70] + ("..." if len(label) > 70 else "")
        if e.get("failure") or e.get("level") == "E":
            col = "#b42318"
        if e["kind"] == "note" or e["frm"] == e["to"]:
            x = _x(lanes, e["frm"])
            o.append(f'<circle cx="{x}" cy="{y - 4}" r="4" fill="{col}"/>')
            o.append(f'<text class="mut" x="{x + 10}" y="{y}">{escape(label)}</text>')
        else:
            x1, x2 = _x(lanes, e["frm"]), _x(lanes, e["to"])
            dash = ' stroke-dasharray="5 3"' if e.get("dir_assumed") else ""
            o.append(f'<line x1="{x1}" y1="{y - 4}" x2="{x2 + (-7 if x2 > x1 else 7)}" y2="{y - 4}" stroke="{col}" stroke-width="1.6"{dash} marker-end="url(#a)"/>')
            mid = (x1 + x2) // 2
            o.append(f'<text class="fg" x="{mid}" y="{y - 8}" text-anchor="middle">{escape(label)}</text>')
        o.append(f'<text class="mut" x="8" y="{y}" font-size="10">+{e["t"]:.3f}s</text>')
        if failing:
            o.append(f'<rect class="bad" x="2" y="{y - 17}" width="{width - 4}" height="{ROW}" fill-opacity="0.10" stroke-opacity="0.6" rx="3"/>')
    if ue["outcome"] == "failed":
        y = TOP + ROW * len(events) + 18
        o.append(f'<text class="bad" x="12" y="{y}" font-weight="700">FAILED</text>')
        for j, w in enumerate(ue.get("why", [])[:6]):
            o.append(f'<text class="fg" x="12" y="{y + 16 * (j + 1)}">{escape(w[:150])}</text>')
    else:
        o.append(f'<text class="ok" x="12" y="{height - 14}" font-weight="700">Attach and PDU session completed</text>')
    o.append("</svg>")
    return "\n".join(o)
