"""SVG route graph for showing a planned delivery path as connected grid nodes."""
from html import escape

import streamlit.components.v1 as components
from team import STAMP
from ui.map_palette import COURIER_COLOR, TERRAIN_COLORS


def show_route_graph(world, route, height=800):
    n = world.n
    cell = 27
    pad = 28
    size = n * cell
    cells = []
    for row in range(n):
        for col in range(n):
            terrain = int(world.grid[row, col])
            color = TERRAIN_COLORS[terrain]
            cells.append(
                f'<rect x="{pad + col * cell}" y="{pad + row * cell}" width="{cell}" height="{cell}" '
                f'fill="{color}" stroke="#ffffff" stroke-width="1"/>'
            )

    points = [(pad + col * cell + cell / 2, pad + row * cell + cell / 2) for row, col in route]
    path_data = " ".join(("M" if i == 0 else "L") + f"{x:.1f},{y:.1f}" for i, (x, y) in enumerate(points))
    route_path = (
        f'<path d="{path_data}" fill="none" stroke="#ffffff" stroke-width="13" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        f'<path d="{path_data}" fill="none" stroke="{COURIER_COLOR}" stroke-width="8" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )

    arrows = []
    nodes = []
    last_index = len(points) - 1
    for i, (x, y) in enumerate(points):
        if i and i < last_index and i % 3 == 0:
            x0, y0 = points[i - 1]
            x1, y1 = points[i + 1]
            dx, dy = x1 - x0, y1 - y0
            length = max((dx * dx + dy * dy) ** .5, 1)
            ux, uy = dx / length, dy / length
            arrows.append(
                f'<path d="M{x - ux * 5:.1f},{y - uy * 5:.1f} L{x + ux * 5:.1f},{y + uy * 5:.1f}" '
                'stroke="#fff" stroke-width="2.4" marker-end="url(#move-arrow)"/>'
            )
        radius = 6.2 if i in (0, last_index) or i % 10 == 0 else 3.2
        fill = "#fff" if radius > 4 else "#efdbca"
        nodes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="{fill}" stroke="{COURIER_COLOR}" stroke-width="2"/>')
        if i in (0, last_index) or i % 10 == 0:
            label = "START" if i == 0 else "END" if i == last_index else str(i)
            nodes.append(
                f'<g transform="translate({x + 8:.1f},{y - 16:.1f})"><rect x="0" y="0" width="{max(30, len(label) * 8 + 10)}" height="19" rx="5" fill="#171717"/>'
                f'<text x="6" y="13.5" fill="#fff" font-size="10" font-weight="700">{label}</text></g>'
            )

    special = []
    for i, (row, col) in enumerate(world.stops, 1):
        x, y = pad + col * cell + cell / 2, pad + row * cell + cell / 2
        special.append(f'<circle cx="{x}" cy="{y}" r="13" fill="#ffffff" stroke="#171717" stroke-width="2"/>')
        special.append(f'<text x="{x}" y="{y + 5}" text-anchor="middle" fill="#171717" font-size="14" font-weight="800">{i}</text>')
    for row, col in world.stations:
        x, y = pad + col * cell + cell / 2, pad + row * cell + cell / 2
        special.append(f'<path d="M{x},{y-8} L{x+8},{y} L{x},{y+8} L{x-8},{y} Z" fill="#b87f59" stroke="#fff" stroke-width="2"/>')
    start_x, start_y = pad + world.start[1] * cell + cell / 2, pad + world.start[0] * cell + cell / 2
    special.append(f'<rect x="{start_x-9}" y="{start_y-9}" width="18" height="18" rx="2" fill="#171717" stroke="#fff" stroke-width="2"/>')

    legend = ['<span><i class="depot"></i>Depot</span>', '<span><i class="stop">1</i>Delivery stop</span>']
    if route:
        legend.append('<span><i class="path"></i>Planned route</span>')
    if world.stations:
        legend.append('<span><i class="station"></i>Charging station</span>')
    for label, terrain in zip(("Road", "Grass", "Mud", "Water", "Wall"), (0, 1, 2, 3, -1)):
        color = TERRAIN_COLORS[terrain]
        legend.append(f'<span><i class="terrain" style="background:{color}"></i>{label}</span>')
    svg = (
        f'<svg viewBox="0 0 {size + pad * 2} {size + pad * 2}" role="img" aria-label="Directed route graph on the delivery grid">'
        '<defs><marker id="move-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#fff"/></marker></defs>'
        + "".join(cells) + route_path + "".join(arrows) + "".join(nodes) + "".join(special) + "</svg>"
    )
    graph_html = f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
*{{box-sizing:border-box}}body{{margin:0;background:#ffffff;font-family:ui-sans-serif,system-ui,sans-serif;color:#171717}}
.map{{display:grid;place-items:center;background:#f5e8da;border:1px solid #dccdc2;border-radius:8px}}
svg{{display:block;width:min(100%,{max(180, height - 108)}px);height:auto}}
.legend{{display:flex;flex-wrap:wrap;gap:8px 15px;padding:12px 0;color:#49382e;font-size:12px}}
.legend span{{display:inline-flex;align-items:center;gap:6px}}
.path{{width:20px;height:4px;background:{COURIER_COLOR};border-radius:4px}}
.stop,.station,.depot,.terrain{{width:13px;height:13px;display:inline-grid;place-items:center;font-style:normal;font-size:9px;font-weight:800}}
.stop{{border-radius:50%;background:#ffffff;color:#171717}}
.station{{background:#b87f59;transform:rotate(45deg)}}.depot{{background:#171717;border-radius:2px}}
.terrain{{border:1px solid #17171755;border-radius:2px}}
.team-credit{{border-top:1px solid #dccdc2;margin:0;padding-top:8px;color:#5c4d45;font-size:11px;line-height:1.4}}
</style></head><body><div class="map">{svg}</div><div class="legend">{"".join(legend)}</div>
<p class="team-credit">{escape(STAMP)}</p></body></html>'''
    components.html(graph_html, height=height, scrolling=True)
