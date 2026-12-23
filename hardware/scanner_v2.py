"""Kartenscanner v2 – komplett neu, druckt ohne Stützmaterial.

Aufruf: .venv\\Scripts\\python hardware\\scanner_v2.py
Ergebnis in hardware/v2/: unterteil.stl, saeule.stl (2× drucken), platte.stl, kartenscanner_v2.3mf, vorschau.png

Prinzip wie beim ScryScanner: Karte über die Rampe in den Schacht schieben, sie bleibt oben auf dem Stapel liegen,
das Handy schaut von oben durch die Platte. Neu:
- Schacht für Karten mit und ohne Hülle (auch doppelt gehüllt)
- achteckige Säulen, liegend gedruckt (Schichten längs = bruchfest), 0,25 mm Spiel statt Presspassung
- Magnete 10 × 2 mm halten Platte und Säulen statt Klemmen
- alles nur senkrechte Wände, 45°-Flächen und kurze Brücken -> kein Support

Koordinaten (mm): Schachtmitte = (0, 0), Hauptlinse genau darüber. x quer, y längs (Säulen hinten bei +y), z hoch.
"""
from pathlib import Path
from typing import NamedTuple
import math
import numpy as np
import trimesh
from shapely.geometry import box, Polygon
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
OUT = HERE / "v2"

# --- Karten ---
# Größte Karte: doppelt gehüllt ca. 68 × 94; ohne Hülle 63 × 88. Schacht mit 1,5 mm Luft zur größten Karte.
BIN_W, BIN_L = 71.0, 97.0
STACK_EXIT = 50.0        # Höhe der Rampenkante über dem Boden = so hoch darf der Stapel werden (~70 gehüllte Karten)

# --- Druck ---
WALL = 2.0               # 5 Bahnen à 0,4 mm
FLOOR = 2.0
FIT = 0.25               # Spiel pro Seite an den Säulen (Original: 0,07 -> zu stramm, Säule brach)

# --- Säulen ---
PILLAR_AF = 14.0         # Achteck, Schlüsselweite
SOCKET_AF = PILLAR_AF + 2 * FIT
PILLAR_X, PILLAR_Y = 30.0, 59.0
BASE_H = 62.0
BASE_SOCKET = 25.0       # Steckt so tief im Unterteil
PLATE_SOCKET = 15.0      # und so tief in der Platte (inkl. Plattenboden)
STORE_AF = PILLAR_AF + 1.0  # Säulenfach im Unterteil: 0,5 mm Luft pro Seite, Säule rutscht leicht rein

# --- Magnete 10 × 2 mm ---
MAG_AF = 10.5            # achteckige Tasche: Innenkreis 10,5 -> 10er-Magnet passt, Decke druckt ohne Support
MAG_D = 2.2

# --- Handy (iPhone 17 Pro in WAKCAS-Hülle, von der ersten Platte übernommen – passt laut Nutzer perfekt) ---
class Phone(NamedTuple):
    """Maße mit Hülle, das Handy von hinten gesehen, Kamera oben. Abstände von der linken und oberen Kante."""
    length: float = 155.0
    width: float = 75.5
    lens_left: float = 20.75   # Mitte der Hauptlinse
    lens_top: float = 26.5
    bump_left: float = 2.75    # Kamerablock bzw. Ausschnitt der Hülle
    bump_top: float = 3.5
    bump_w: float = 70.0
    bump_h: float = 46.5

    def check(self):
        ok = (120 <= self.length <= 185 and 60 <= self.width <= 95 and 0 <= self.bump_left and 0 <= self.bump_top
              and 5 <= self.bump_w <= self.width - self.bump_left and 5 <= self.bump_h <= 75
              and self.bump_left <= self.lens_left <= self.bump_left + self.bump_w
              and self.bump_top <= self.lens_top <= self.bump_top + self.bump_h
              and self.lens_top <= PILLAR_Y - SOCKET_AF / 2 - 3 - CLEAR - RIM_W)  # Handy darf nicht an die Säulen stoßen
        if not ok:
            raise ValueError(self)


PHONE_R = 4.0
CLEAR, OPEN_CLEAR = 0.6, 1.5
SLAB = 3.0               # Plattenboden
RIM_W, RIM_H = 4.0, 6.0  # Rand ums Handy: führt das Handy und macht die Platte steif
PHONE_OVERHANG = 20.0    # Handy-Unterkante darf vorne frei überstehen -> Platte kürzer, passt auf 200er-Druckbetten

LENS_H = 171.0           # Linse über dem Schachtboden – wie beim Original, dort funktioniert Zoom/Schärfe


def rrect(x0, y0, x1, y1, r):
    return box(x0 + r, y0 + r, x1 - r, y1 - r).buffer(r, quad_segs=12)


def octagon(af, cx=0.0, cy=0.0):
    """Regelmäßiges Achteck, Flächen parallel zu den Achsen (liegt flach auf, Decken haben 45°)."""
    r = af / 2 / math.cos(math.pi / 8)
    return Polygon([(cx + r * math.cos(math.pi / 8 + k * math.pi / 4), cy + r * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)])


def prism(poly, z0, z1):
    parts = [trimesh.creation.extrude_polygon(g, z1 - z0) for g in getattr(poly, "geoms", [poly]) if g.area > 0.01]
    m = trimesh.util.concatenate(parts) if len(parts) > 1 else parts[0]
    m.apply_translation([0, 0, z0])
    return m


def along_y(poly, y0, y1):
    """Profil in der x/z-Ebene (z als -y übergeben) entlang y extrudieren – für liegende Tunnel."""
    m = prism(poly, y0, y1)
    m.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))  # (x, y, z) -> (x, z, -y)
    return m


def union(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = out.union(m, engine="manifold")
    return out


def minus(a, *ms):
    for m in ms:
        a = a.difference(m, engine="manifold")
    return a


# ---------------- Unterteil ----------------
def base():
    bx, by = BIN_W / 2, BIN_L / 2
    ramp_front = -by - WALL - 46.0
    back = PILLAR_Y + SOCKET_AF / 2 + WALL + 1.0
    side = max(bx + WALL, PILLAR_X + SOCKET_AF / 2 + WALL)
    outline = unary_union([
        rrect(-bx - WALL, ramp_front, bx + WALL, by + WALL, 4),                   # Rampe + Schacht
        rrect(-side, by - 6, side, back, 4),                                       # hinterer Block mit den Säulen
    ])
    body = prism(outline, 0, BASE_H)
    # Säulenfächer: flache Seitenleisten unten mit je einem liegenden Achteck-Tunnel, vorne offen, hinten Magnet.
    # Die breitere Grundfläche steht nebenbei stabiler unter dem 17 cm hohen Turm.
    store_x = bx + WALL + STORE_AF / 2
    skirt_x = store_x + STORE_AF / 2 + WALL
    skirt_h = FLOOR + STORE_AF + WALL
    body = union(body, prism(rrect(-skirt_x, ramp_front, skirt_x, back, 4), 0, skirt_h))
    tz = FLOOR + STORE_AF / 2
    for s in (-1, 1):
        cx = s * store_x
        y_end = ramp_front + pillar_length() + 1.0                                 # 1 mm Luft hinter der Säule
        body = minus(body,
                     along_y(octagon(STORE_AF, cx, -tz), ramp_front - 1, y_end),
                     along_y(octagon(MAG_AF, cx, -tz), y_end - 0.01, y_end + MAG_D),
                     # Griffmulde vorne: Säulenende von oben freilegen, zum Herausschieben
                     prism(box(cx - STORE_AF / 2, ramp_front - 1, cx + STORE_AF / 2, ramp_front + 15), tz, skirt_h + 1))
    # Schacht
    body = minus(body, prism(box(-bx, -by, bx, by), FLOOR, BASE_H + 1))
    # Vorderwand des Schachts endet an der Rampenkante
    body = minus(body, prism(box(-bx, -by - WALL - 0.01, bx, -by + 0.01), STACK_EXIT, BASE_H + 1))
    # Rampe: fällt von der Vorderkante (Höhe BASE_H) zur Schachtkante (STACK_EXIT). Darunter bleibt das Modell voll –
    # der Slicer füllt das mit dünner Füllung (10–15 %), das ist leichter als Rippen und braucht keine Brücken.
    y0, y1 = ramp_front, -by
    YZX = np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]])  # Profil (y, z) extrudiert entlang x
    above = trimesh.creation.extrude_polygon(Polygon([(y0 - 1, BASE_H), (y1, STACK_EXIT), (y1 + 0.01, BASE_H + 1), (y0 - 1, BASE_H + 1)]), 2 * bx)
    above.apply_transform(YZX); above.apply_translation([-bx, 0, 0])
    body = minus(body, above)
    # Unter der Rampe aushöhlen: Unterseite steigt im 45°-Winkel von der Schachtwand nach vorne (druckt ohne Support),
    # vorne bleibt eine 2-mm-Lippe. Spart die volle Front- und Seitenhaut des Keils.
    yw = -by - WALL
    za = BASE_H - 2 - (yw - y0)
    under = trimesh.creation.extrude_polygon(Polygon([(yw, -1), (yw, za), (y0 - 1, za + (yw - y0 + 1)), (y0 - 1, -1)]), 2 * bx)
    under.apply_transform(YZX); under.apply_translation([-bx, 0, 0])
    body = minus(body, under)
    # Griffmulden links/rechts am Schacht, um den Stapel herauszunehmen
    for x0, x1 in ((-bx - WALL - 5, -bx + 5), (bx - 5, bx + WALL + 5)):
        body = minus(body, prism(rrect(x0, -15, x1, 15, 3), 22, BASE_H + 1))
    # Säulenschächte + Magnettaschen
    for s in (-1, 1):
        cx = s * PILLAR_X
        body = minus(body,
                     prism(octagon(SOCKET_AF, cx, PILLAR_Y), BASE_H - BASE_SOCKET, BASE_H + 1),
                     prism(octagon(SOCKET_AF + 1.2, cx, PILLAR_Y), BASE_H - 0.8, BASE_H + 1),  # Einführschräge (gestuft)
                     prism(octagon(MAG_AF, cx, PILLAR_Y), BASE_H - BASE_SOCKET - MAG_D, BASE_H - BASE_SOCKET + 0.01))
    return body


# ---------------- Einsatz für Karten ohne Hülle ----------------
NAKED_W, NAKED_L = 64.0, 89.5   # Karte 63 × 88 + Luft
LINER_H = STACK_EXIT - 5        # unter der Rampenkante, damit die Karte hineinfällt


def liner():
    """Rahmen, der in den Schacht gelegt wird: Karten ohne Hülle liegen dann immer an derselben Stelle."""
    o = box(-BIN_W / 2 + 0.3, -BIN_L / 2 + 0.3, BIN_W / 2 - 0.3, BIN_L / 2 - 0.3)
    i = box(-NAKED_W / 2, -NAKED_L / 2, NAKED_W / 2, NAKED_L / 2)
    m = prism(o.difference(i), 0, LINER_H)
    # Griffmulden wie am Unterteil, zum Herausnehmen von Stapel und Rahmen
    for x0, x1 in ((-BIN_W / 2 - 1, -NAKED_W / 2 + 1), (NAKED_W / 2 - 1, BIN_W / 2 + 1)):
        m = minus(m, prism(rrect(x0, -15, x1, 15, 2), 20 - FLOOR, LINER_H + 1))
    return m


# ---------------- Säule ----------------
def pillar_length():
    plate_bottom = FLOOR + LENS_H - SLAB
    return (plate_bottom + PLATE_SOCKET) - (BASE_H - BASE_SOCKET)


def pillar():
    L = pillar_length()
    p = prism(octagon(PILLAR_AF), 0, L)
    # 0,6-mm-Fase an beiden Enden (achteckig gestuft), Magnettaschen in beiden Stirnflächen
    for z0, z1 in ((-0.01, 0.6), (L - 0.6, L + 0.01)):
        ring = prism(octagon(PILLAR_AF + 2), z0, z1).difference(prism(octagon(PILLAR_AF - 1.2), z0 - 1, z1 + 1), engine="manifold")
        p = minus(p, ring)
    p = minus(p, prism(octagon(MAG_AF), -0.01, MAG_D), prism(octagon(MAG_AF), L - MAG_D, L + 0.01))
    # liegend drucken: Achse entlang y, eine Achteckfläche nach unten
    p.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))
    p.apply_translation(-p.bounds[0])
    return p, L


# ---------------- Platte ----------------
def plate(phone=Phone()):
    phone.check()
    # Handy liegt Bildschirm oben, Kamera-Ende Richtung Säulen; von oben gesehen ist die Rückseite gespiegelt
    pr, pt = phone.lens_left - phone.bump_left, phone.lens_top - phone.bump_top
    pl, pb = pr - phone.bump_w, pt - phone.bump_h
    ph = (phone.lens_left - phone.width, phone.lens_top - phone.length, phone.lens_left, phone.lens_top)
    inner = rrect(ph[0] - CLEAR, ph[1] - CLEAR, ph[2] + CLEAR, ph[3] + CLEAR, PHONE_R + CLEAR)
    outer = rrect(ph[0] - CLEAR - RIM_W, ph[1] - CLEAR - RIM_W, ph[2] + CLEAR + RIM_W, ph[3] + CLEAR + RIM_W, PHONE_R + CLEAR + RIM_W)
    front = ph[1] + PHONE_OVERHANG
    block_y0, block_y1 = PILLAR_Y - SOCKET_AF / 2 - 3, PILLAR_Y + SOCKET_AF / 2 + 3
    block_x0 = min(ph[0] - CLEAR - RIM_W, -PILLAR_X - SOCKET_AF / 2 - 3)
    block_x1 = max(ph[2] + CLEAR + RIM_W, PILLAR_X + SOCKET_AF / 2 + 3)
    block = rrect(block_x0, block_y0, block_x1, block_y1, 4)
    # Seitenränder bis zum Block verlängern: durchgehende Längsrippen
    left_rail = box(ph[0] - CLEAR - RIM_W, ph[1], ph[0] - CLEAR, block_y0 + 1)
    right_rail = box(ph[2] + CLEAR, ph[1], ph[2] + CLEAR + RIM_W, block_y0 + 1)
    slab_outline = unary_union([outer, block, box(block_x0 + 4, ph[3], block_x1 - 4, block_y0 + 1)]).intersection(
        box(-500, front, 500, 500))
    p = prism(slab_outline, 0, SLAB)
    rim = unary_union([outer.difference(inner), left_rail, right_rail]).intersection(box(-500, front, 500, block_y0 + 1))
    # vorne offen lassen (Handy dort greifen)
    rim = rim.difference(box(-500, -500, 500, ph[1] + 25))
    p = union(p, prism(rim, SLAB - 0.01, SLAB + RIM_H), prism(block, SLAB - 0.01, PLATE_SOCKET + MAG_D + 1.0))
    # Fenster im Plattenboden unter der Handymitte: spart Material, das Handy liegt auf Rand und Stegen
    window = rrect(ph[0] + 10, front + 8, ph[2] - 10, pb - OPEN_CLEAR - 10, 6)
    p = minus(p, prism(window, -1, SLAB + 1))
    # Kamera-Öffnung
    opening = rrect(pl - OPEN_CLEAR, pb - OPEN_CLEAR, pr + OPEN_CLEAR, pt + OPEN_CLEAR, 4.0)
    p = minus(p, prism(opening, -1, SLAB + RIM_H + 1))
    for s in (-1, 1):
        cx = s * PILLAR_X
        p = minus(p,
                  prism(octagon(SOCKET_AF, cx, PILLAR_Y), -1, PLATE_SOCKET - 0.01 * 0),
                  prism(octagon(SOCKET_AF + 1.2, cx, PILLAR_Y), -1, 0.8),
                  prism(octagon(MAG_AF, cx, PILLAR_Y), PLATE_SOCKET - 0.01, PLATE_SOCKET + MAG_D))
        # Übergang Säulenloch -> Magnettasche als 45°-Treppe statt flacher Decke (druckt ohne Support)
        steps = int((SOCKET_AF - MAG_AF) / 2 / 0.4)
        for i in range(steps):
            p = minus(p, prism(octagon(SOCKET_AF - 0.8 * (i + 1), cx, PILLAR_Y), PLATE_SOCKET - 0.01 + 0.4 * i, PLATE_SOCKET + 0.4 * (i + 1)))
    return p, ph, opening


def check_overhangs(m, name, limit_deg=46):
    """Grober Support-Check: nach unten zeigende Flächen flacher als 45° außer auf dem Druckbett (z=0)."""
    n = m.face_normals
    down = n[:, 2] < -math.cos(math.radians(limit_deg))
    zmin = m.vertices[m.faces].min(axis=(1))[:, 2]
    bad = down & (zmin > 0.05)
    area = m.area_faces[bad].sum()
    print(f"{name}: Überhang-Fläche {area:.0f} mm² (Brücken/Decken, siehe Kommentar)")
    return area


def main():
    OUT.mkdir(exist_ok=True)
    b = base()
    pi, L = pillar()
    pl, ph, opening = plate()
    for m, n in ((b, "Unterteil"), (pi, "Säule"), (pl, "Platte")):
        assert m.is_watertight, f"{n} nicht geschlossen"
    b.export(OUT / "unterteil.stl"); pi.export(OUT / "saeule.stl"); pl.export(OUT / "platte.stl")
    li = liner(); assert li.is_watertight
    li.export(OUT / "einsatz_ohne_huelle.stl")
    print(f"Einsatz: {li.extents[0]:.0f} × {li.extents[1]:.0f} × {li.extents[2]:.0f} mm, geschätzt {min(li.volume, li.area * 0.6) / 1000 * 1.24:.0f} g")

    # Alles in eine 3MF, nebeneinander auf einem 256er-Bett (Platte 178 mm lang passt auch auf 180er-Betten einzeln)
    scene = trimesh.Scene()
    def place(m, x, y, name):
        mm = m.copy(); mm.apply_translation([x - mm.bounds[0][0], y - mm.bounds[0][1], -mm.bounds[0][2]]); scene.add_geometry(mm, node_name=name, geom_name=name)
    place(b, 2, 20, "Unterteil"); place(pl, 118, 20, "Platte")
    place(pi, 223, 20, "Saeule_1"); place(pi, 240, 20, "Saeule_2")
    assert max(g.bounds[1][0] for g in scene.geometry.values()) <= 256, "passt nicht aufs 256er-Bett"
    scene.export(OUT / "kartenscanner_v2.3mf")

    PLA = 1.24  # g/cm³
    for m, n, k in ((b, "Unterteil", 1), (pi, "Säule", 2), (pl, "Platte", 1)):
        e = m.extents
        print(f"{n}: {e[0]:.0f} × {e[1]:.0f} × {e[2]:.0f} mm, Modellvolumen {m.volume / 1000:.0f} cm³ ({m.volume / 1000 * PLA:.0f} g bei 100 %) × {k}")
        check_overhangs(m, n)
        shell = min(m.volume, m.area * 0.6)  # grob: ~0,6 mm Außenhaut je Fläche (Wände/Boden/Deckel), Rest 15 % Füllung
        print(f"   geschätzt gedruckt: {(shell + 0.15 * (m.volume - shell)) / 1000 * PLA:.0f} g")
    print(f"Säulenlänge {L:.1f} mm, Linse {LENS_H:.0f} mm über dem Schachtboden")
    preview(b, pi, pl, ph, L)


def preview(b, pi, pl, ph, L):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    # Zusammenbau: Säulen senkrecht in die Schächte, Platte oben drauf
    parts = [(b, (0.95, .55, .25))]
    for s in (-1, 1):
        p = pi.copy(); p.apply_translation(-p.bounds.mean(0))
        p.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
        p.apply_translation([s * PILLAR_X, PILLAR_Y, BASE_H - BASE_SOCKET + L / 2]); parts.append((p, (.9, .9, .9)))
    q = pl.copy(); q.apply_translation([0, 0, FLOOR + LENS_H - SLAB]); parts.append((q, (.35, .6, .95)))
    fig = plt.figure(figsize=(14, 7))
    for i, (el, az) in enumerate(((25, -60), (25, 30))):
        ax = fig.add_subplot(1, 2, i + 1, projection="3d")
        light = np.array([.3, -.5, .8]); light /= np.linalg.norm(light)
        for m, col in parts:
            sh = (np.clip(m.face_normals @ light, 0, 1) * .65 + .35)[:, None] * np.array(col)
            ax.add_collection3d(Poly3DCollection(m.vertices[m.faces], facecolors=sh, edgecolor="none"))
        ax.set_xlim(-110, 110); ax.set_ylim(-140, 80); ax.set_zlim(0, 220); ax.set_box_aspect((220, 220, 220))
        ax.view_init(el, az); ax.set_axis_off()
    fig.suptitle("Kartenscanner v2 – Zusammenbau")
    fig.savefig(OUT / "vorschau.png", dpi=80, bbox_inches="tight")

    # Maßzeichnung: Platte von oben (mit Handy), Unterteil von oben, Seitenschnitt des Zusammenbaus
    fig, axs = plt.subplots(1, 3, figsize=(16, 8), gridspec_kw={"width_ratios": [1, 1, 1.4]})
    def outline(ax, m, z, color, label=None):
        sec = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
        poly, _ = sec.to_2D(to_2D=np.eye(4))
        for i, g in enumerate(poly.polygons_full):
            ax.fill(*g.exterior.xy, color=color, label=label if i == 0 else None)
            for h in g.interiors:
                ax.fill(*h.xy, color="white")
    outline(axs[0], pl, 1.0, "#9fc0ec", "Plattenboden")
    outline(axs[0], pl, SLAB + 1, "#3d6fb6", "Rand / Block")
    axs[0].plot(*rrect(*ph, PHONE_R).exterior.xy, color="#e2412f", lw=1.5, label="iPhone mit Hülle")
    axs[0].plot(0, 0, "o", color="#e2412f", ms=7, label="Hauptlinse = Schachtmitte")
    axs[0].set_title("Platte von oben"); axs[0].legend(loc="lower right", fontsize=7)
    outline(axs[1], b, 1.0, "#f3c08a", "Boden")
    outline(axs[1], b, BASE_H - 1, "#e07b2e", "Wände oben")
    axs[1].plot(*box(-31.5, -44, 31.5, 44).exterior.xy, color="#555", ls="--", lw=1, label="Karte ohne Hülle")
    axs[1].plot(*box(-34, -47, 34, 47).exterior.xy, color="#e2412f", lw=1, label="doppelt gehüllt")
    axs[1].set_title("Unterteil von oben"); axs[1].legend(loc="lower right", fontsize=7)
    for m, col in parts:
        sec = m.section(plane_origin=[0.5, 0, 0], plane_normal=[1, 0, 0])
        if sec is None:
            continue
        for e in sec.entities:
            pts = sec.vertices[e.points]; axs[2].plot(pts[:, 1], pts[:, 2], color=np.array(col) * .8, lw=1)
    for s_ in (-1, 1):
        m = parts[1 if s_ < 0 else 2][0]
        sec = m.section(plane_origin=[s_ * PILLAR_X, 0, 0], plane_normal=[1, 0, 0])
        for e in sec.entities:
            pts = sec.vertices[e.points]; axs[2].plot(pts[:, 1], pts[:, 2], color="#888", lw=.8)
    axs[2].annotate("", xy=(0, FLOOR), xytext=(0, FLOOR + LENS_H), arrowprops=dict(arrowstyle="<->", color="#e2412f"))
    axs[2].text(3, FLOOR + LENS_H / 2, f"{LENS_H:.0f} mm Linse → Schachtboden", color="#e2412f", fontsize=8)
    axs[2].set_title("Seitenschnitt Zusammenbau")
    for ax in axs:
        ax.set_aspect("equal"); ax.grid(alpha=.25)
    fig.savefig(OUT / "zeichnung.png", dpi=80, bbox_inches="tight")


if __name__ == "__main__":
    main()
