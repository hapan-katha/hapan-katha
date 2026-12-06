"""Toon Twist characters on a real skeleton, drawn by rml_character.py (Rive's text format, no Rive runtime).

The look stays Toon Twist's own (round white heads, stick limbs, white gloves, belt and buckle, hats), but the
characters move like a studio rig:
  - bones for arms and legs: walk and run cycles with real knees, sitting, jump tucks, flailing falls
  - a state machine that BLENDS between poses instead of snapping (gestures, sitting down, standing up)
  - faces that move smoothly from one emotion to the next (brows, lids, eyes, mouth, sweat, tears)
  - 9 mouth shapes for speech, a small talking head-bob, glove hands that point, open, grip and cover the face

The rig is generated here for each character's look (build, colours, hair, mustache, glasses), so the repo only
needs this file and rml_character.py. cartoon_bot.draw_character uses it automatically when both are present.
"""
import hashlib
import json
import math
import tempfile
from pathlib import Path

import cairo

cb = None  # the engine (cartoon_bot), set by install()
RIG_VERSION = "4"
R = 108.0  # head radius, same as the classic drawing
ARM = 72.0  # upper arm and forearm length
INK = (0.15, 0.15, 0.21)
WHITE = (1.0, 1.0, 1.0)
MOUTH = (0.45, 0.1, 0.15)
TONGUE = (0.92, 0.42, 0.45)
TEAR = (0.45, 0.75, 1.0)
PI = math.pi

EMOTIONS = ["neutral", "happy", "sad", "shocked", "angry", "nervous", "smug", "crying"]
LOCO = ["Stand", "Walk", "Run", "Sit", "Air", "Floor"]  # Floor: sat down hard on the ground, legs out in front
GESTURES = ["Rest", "Explain", "Offer", "Beat", "Explain2", "Both Up", "Point", "Shrug", "Celebrate", "Facepalm",
            "Hug", "Rest Seated", "Desk", "Jump Arms", "Flail", "Run Arms", "Sprawl", "Floor Arms", "Pull Arms"]
G = {n: i for i, n in enumerate(GESTURES)}
TALK_MAP = {"explain": G["Explain"], "offer": G["Offer"], "beat": G["Beat"], "explain2": G["Explain2"],
            "both_up": G["Both Up"]}
VISEMES = ["MBP", "AI", "E", "O", "UW", "FV", "LTH", "Wide", "Small"]


# ----------------------------------------------------------------- tiny XML helpers
def I(name):
    return "t:" + name.replace(" ", "_")


def _n(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        s = f"{v:.4f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(v)


def _attrs(kw):
    return "".join(f' {k}="{_n(v)}"' for k, v in kw.items() if v is not None)


def hexc(rgb, a=1.0):
    return "%02X%02X%02X%02X" % (round(max(0, min(1, a)) * 255), *(max(0, min(255, round(c * 255))) for c in rgb))


class _Names:
    n = 0


def _auto():
    _Names.n += 1
    return f"s{_Names.n}"


def NODE(name, *kids, tag="Node", **kw):
    return f'<{tag} name="{name}" id="{I(name)}"{_attrs(kw)}>{"".join(kids)}</{tag}>'


def SOLO(name, active, *kids, **kw):
    return NODE(name, *kids, tag="Solo", activeComponentId=I(active), **kw)


def SHAPE(geom, *paints, name=None, clip=None, **kw):
    name = name or _auto()
    c = f'<ClippingShape sourceId="{I(clip)}"/>' if clip else ""
    return f'<Shape name="{name}" id="{I(name)}"{_attrs(kw)}>{geom}{"".join(paints)}{c}</Shape>'


def ROOTBONE(name, *kids, **kw):
    return NODE(name, *kids, tag="RootBone", **kw)


def BONE(name, *kids, **kw):
    return NODE(name, *kids, tag="Bone", **kw)


def FILL(rgb, a=1.0):
    return f'<Fill><SolidColor colorValue="{hexc(rgb, a)}"/></Fill>'


def SOFT(rgb, a, strength, ox, oy):
    """Soft inner shading: the colour shows where the shape, shifted by (ox, oy), doesn't cover it."""
    return (f'<Fill fillRule="clockwise"><SolidColor colorValue="{hexc(rgb, a)}"/>'
            f'<Feather inner="true" strength="{_n(float(strength))}" offsetX="{_n(float(ox))}" '
            f'offsetY="{_n(float(oy))}"/></Fill>')


def STROKE(w, rgb=INK, a=1.0):
    return (f'<Stroke thickness="{_n(float(w))}" cap="round" join="round">'
            f'<SolidColor colorValue="{hexc(rgb, a)}"/></Stroke>')


def ELL(w, h):
    return f'<Ellipse width="{_n(float(w))}" height="{_n(float(h))}"/>'


def RECT(w, h, r=0.0, ox=0.5, oy=0.5):
    return (f'<Rectangle width="{_n(float(w))}" height="{_n(float(h))}" cornerRadiusTL="{_n(float(r))}" '
            f'originX="{_n(float(ox))}" originY="{_n(float(oy))}"/>')


def PATH(start, segs, closed=False):
    """start (x, y) and segments ("L", end) / ("C", c1, c2, end), like Cairo -> an RML PointsPath."""
    vs = [{"p": start, "in": start, "out": start}]
    for sg in segs:
        prev = vs[-1]
        if sg[0] == "L":
            vs.append({"p": sg[1], "in": sg[1], "out": sg[1]})
        else:
            prev["out"] = sg[1]
            vs.append({"p": sg[3], "in": sg[2], "out": sg[3]})
    if closed and len(vs) > 2 and math.dist(vs[-1]["p"], vs[0]["p"]) < 0.01:
        vs[0]["in"] = vs[-1]["in"]
        vs.pop()
    out = []
    for v in vs:
        x, y = v["p"]
        di, do = math.dist(v["in"], v["p"]), math.dist(v["out"], v["p"])
        ri = math.atan2(v["in"][1] - y, v["in"][0] - x) if di > 1e-6 else 0.0
        ro = math.atan2(v["out"][1] - y, v["out"][0] - x) if do > 1e-6 else 0.0
        out.append(f'<CubicDetachedVertex x="{_n(float(x))}" y="{_n(float(y))}" inRotation="{_n(ri)}" '
                   f'inDistance="{_n(di)}" outRotation="{_n(ro)}" outDistance="{_n(do)}"/>')
    return f'<PointsPath isClosed="{_n(bool(closed))}">{"".join(out)}</PointsPath>'


def ARC(cx, cy, r, a0, a1):
    n = max(1, math.ceil(abs(a1 - a0) / (PI / 2)))
    d = (a1 - a0) / n
    k = 4 / 3 * math.tan(d / 4) * r

    def pt(a):
        return cx + r * math.cos(a), cy + r * math.sin(a)

    segs = []
    for i in range(n):
        u, v = a0 + i * d, a0 + (i + 1) * d
        p0, p1 = pt(u), pt(v)
        segs.append(("C", (p0[0] - k * math.sin(u), p0[1] + k * math.cos(u)),
                     (p1[0] + k * math.sin(v), p1[1] - k * math.cos(v)), p1))
    return pt(a0), segs


def LINE(*pts):
    return PATH(pts[0], [("L", p) for p in pts[1:]])


# ----------------------------------------------------------------- animation helpers
class Anim:
    def __init__(self, name, frames=1, loop=False):
        self.name, self.frames, self.loop = name, frames, loop
        self.tracks = {}

    def key(self, obj, prop, value, frame=0, interp="linear"):
        self.tracks.setdefault((I(obj), prop), []).append((frame, value, interp))
        return self

    def xml(self):
        by_obj = {}
        for (oid, prop), ks in self.tracks.items():
            by_obj.setdefault(oid, []).append((prop, ks))
        body = []
        for oid, props in by_obj.items():
            kp = []
            for prop, ks in props:
                kfs = []
                for fr, v, it in sorted(ks, key=lambda k: k[0]):
                    if isinstance(v, str):
                        kfs.append(f'<KeyFrameId value="{v}" frame="{_n(float(fr))}"/>')
                    else:
                        kfs.append(f'<KeyFrameDouble value="{_n(float(v))}" frame="{_n(float(fr))}" '
                                   f'interpolationType="{it}"/>')
                kp.append(f'<KeyedProperty property="{prop}">{"".join(kfs)}</KeyedProperty>')
            body.append(f'<KeyedObject objectId="{oid}">{"".join(kp)}</KeyedObject>')
        loop = ' loopValue="loop"' if self.loop else ""
        return (f'<LinearAnimation fps="60" duration="{self.frames}"{loop} name="{self.name}" '
                f'id="{I("an " + self.name)}">{"".join(body)}</LinearAnimation>')


def ik(ax, ay, bx, by, l1, l2, bend, slack=0.985):
    """Two-bone limb from a toward b: (joint, end). bend picks the side the joint goes to."""
    dx, dy = bx - ax, by - ay
    d = math.hypot(dx, dy) or 1e-6
    reach = (l1 + l2) * slack
    if d > reach:
        bx, by, d = ax + dx / d * reach, ay + dy / d * reach, reach
    d = max(d, abs(l1 - l2) + 1e-3)
    a = math.atan2(by - ay, bx - ax)
    off = math.acos(max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))))
    ang = a + bend * off
    return (ax + l1 * math.cos(ang), ay + l1 * math.sin(ang)), (bx, by)


def _wrap(a):
    return (a + PI) % (2 * PI) - PI


# ----------------------------------------------------------------- the rig
def spec(look):
    B = cb.BUILDS.get(look.get("build"), cb.BUILDS["average"])
    leg, wf = float(B["leg"]), float(B["wide"])
    return {"leg": leg, "wf": wf, "seg": (leg - 10) / 2, "sx": 62 * wf, "sy": -140.0, "hip": 26 * wf,
            "tw": 144 * wf, "seat": leg * 0.58, "wide_cheer": bool(look.get("beauty"))}


HAND_STYLE = "black"  # lines | black | white
HAND, HAND_X, FINGER, HAND_LINE = 15.0, 3.0, 7.0, 3.0  # palm radius, palm centre, finger width, outline


def _capsule(a, b, w, paint):
    """A round-ended bar from a to b (hand units, from the palm's centre)."""
    (ax, ay), (bx, by) = a, b
    ln = math.hypot(bx - ax, by - ay) * HAND + w
    return SHAPE(RECT(ln, w, w / 2), paint, x=HAND_X + (ax + bx) / 2 * HAND, y=(ay + by) / 2 * HAND,
                 rotation=math.atan2(by - ay, bx - ax))


def _pol(deg, r):
    return (r * math.cos(math.radians(deg)), r * math.sin(math.radians(deg)))


def _fingers(name, fingers, over=()):
    C = (0.0, 0.0)
    if HAND_STYLE == "lines":  # the classic round white hand, fingers as short black lines
        kids = [SHAPE(ELL(2 * HAND, 2 * HAND), FILL(WHITE), STROKE(5), x=HAND_X)]
        kids += [_capsule(C, _pol(d, r + 0.12), 5.5, FILL(INK)) for d, r in fingers]
        kids = [_capsule(_pol(d, 0.55), _pol(d + 12, 0.95), 4.0, FILL(INK)) for d in over] + kids
        return NODE(name, *kids)
    if HAND_STYLE == "black":  # one solid black hand
        kids = [_capsule(C, _pol(d, r), FINGER + 1.5, FILL(INK)) for d, r in fingers]
        kids.append(SHAPE(ELL(2 * HAND + 3, 1.9 * HAND + 3), FILL(INK), x=HAND_X))
        return NODE(name, *kids)
    o = HAND_LINE  # white glove: all the fills sit on top of all the outlines
    front = []
    for d in over:
        a, b2 = _pol(d - 95, 0.75), _pol(d + 60, 0.25)
        front += [_capsule(a, b2, FINGER, FILL(WHITE)), _capsule(a, b2, FINGER + 2 * o, FILL(INK))]
    fills = [_capsule(C, _pol(d, r), FINGER, FILL(WHITE)) for d, r in fingers]
    fills.append(SHAPE(ELL(2 * HAND, 1.9 * HAND), FILL(WHITE), x=HAND_X))
    lines = [_capsule(C, _pol(d, r), FINGER + 2 * o, FILL(INK)) for d, r in fingers]
    lines.append(SHAPE(ELL(2 * HAND + 2 * o, 1.9 * HAND + 2 * o), FILL(INK), x=HAND_X))
    return NODE(name, *front, *fills, *lines)


def _hands(p):
    relaxed = _fingers(f"{p} Relaxed", [(-17, 1.42), (3, 1.42), (23, 1.42), (-62, 1.22)])
    open_ = _fingers(f"{p} Open", [(-25, 1.78), (2, 1.78), (29, 1.78), (-80, 1.45)])
    point = _fingers(f"{p} Point", [(-6, 2.15), (24, 1.12), (52, 1.05)], over=(0,))
    fist = _fingers(f"{p} Fist", [(-30, 1.12), (0, 1.12), (30, 1.12)], over=(0,))
    gaps = [SHAPE(LINE((45 - 50 + k * 25, 18), (45 - 50 + k * 25, 3)), STROKE(4)) for k in (1, 2, 3)]
    flat_fill = (0.97, 0.97, 1.0) if HAND_STYLE != "black" else INK
    flat = NODE(f"{p} Flat", *gaps, SHAPE(ELL(100, 48), FILL(flat_fill), STROKE(5), x=45.0))
    return SOLO(f"{p} Hand Shapes", f"{p} Relaxed", relaxed, fist, point, open_, flat)


def _arm(p, side, S, col, cuff=None):
    if S.get("wide_cheer"):  # Sinhala page: thicker arms with an ink outline, so hands never look cut off
        stick = lambda: SHAPE(RECT(ARM + 20, 22, 11), FILL(col), STROKE(5), x=ARM / 2)
    else:
        stick = lambda: SHAPE(RECT(ARM + 12, 12, 6), FILL(col), x=ARM / 2)
    band = ([SHAPE(RECT(30, 34, 7), FILL(cuff), SOFT((0.6, 0.4, 0.05), 0.4, 4, 0, 4), STROKE(4), x=ARM - 22),
             SHAPE(LINE((ARM - 22, -15), (ARM - 22, 15)), STROKE(3, (0.75, 0.55, 0.12)))] if cuff else [])
    return NODE(f"{p} Swing",
                ROOTBONE(f"{p} Upper",
                         BONE(f"{p} Fore", NODE(f"{p} Hand", _hands(p), x=ARM), *band, stick(), length=ARM),
                         stick(), length=ARM, rotation=PI / 2),
                x=side * S["sx"], y=S["sy"])


def _leg(p, side, S, col, w=13):
    seg = S["seg"]
    stick = lambda: SHAPE(RECT(seg + w, w, w / 2), FILL(col), *([STROKE(4)] if w > 13 else []), x=seg / 2)
    return ROOTBONE(f"{p} Thigh",
                    BONE(f"{p} Shin", NODE(f"{p} Foot", SHAPE(ELL(44, 20), FILL(INK), x=10.0, y=4.0),
                                           x=seg, rotation=-PI / 2),
                         stick(), length=seg),
                    stick(), x=side * S["hip"], y=0.0, rotation=PI / 2, length=seg)


SKIRT_ROLES = {"villager": 0.84, "elder": 0.9, "villager_f": 0.9, "teacher_saree": 0.94,  # hem height (x leg)
               "kandyan_king": 0.8, "andare": 0.84}
SKIRT_ROLES["villager_f"] = 0.97  # the redda reaches the ankles
SAREE = {"col": (0.8, 0.3, 0.4)}


def _flowers(col, x0, x1, y0, y1, clip, step=44, size=1.0):
    """A small flower print (five petals and a centre) over a cloth, clipped to it: redda and hatte."""
    petal = tuple(min(1, c * 0.55 + 0.5) for c in col)
    centre = tuple(c * 0.55 for c in col)
    out = []
    for j, y in enumerate(range(int(y0), int(y1), step)):
        for x in range(int(x0) + (step // 2 if j % 2 else 0), int(x1), step):
            out.append(SHAPE(ELL(7 * size, 7 * size), FILL(centre), x=float(x), y=float(y), clip=clip))
            out += [SHAPE(ELL(9 * size, 9 * size), FILL(petal), x=x + math.cos(a) * 7 * size,
                          y=y + math.sin(a) * 7 * size, clip=clip) for a in (k * 2 * PI / 5 for k in range(5))]
    return out


RUN_FOLD = ("villager", "elder", "andare")  # men who fold the sarong up to run
FLOOR_H = 44.0  # how high the hips are when sitting on the ground


def _skirt_floor(role, S, col):
    """The wrap cloth of someone sitting on the ground with the legs stretched out in front (after a fall)."""
    leg, hw = S["leg"], S["tw"] / 2
    ln = leg * SKIRT_ROLES[role] + 8  # how far the cloth reaches along the legs
    light = tuple(min(1, c * 1.25 + 0.08) for c in col)
    dark = tuple(c * 0.75 for c in col)
    clip = "Skirt Floor Clip"
    outline = PATH((-hw + 4, -16), [("L", (hw - 4, -16)), ("C", (hw + 20, -40), (ln * 0.6, -36), (ln - 6, -26)),
                                    ("C", (ln + 6, -12), (ln + 8, 20), (ln, FLOOR_H - 2)),
                                    ("L", (-hw + 10, FLOOR_H)), ("C", (-hw - 6, FLOOR_H - 4), (-hw - 4, 4),
                                                                  (-hw + 4, -16))], closed=True)
    kids = []
    if role in ("villager", "elder") and sum(col) <= 2.6:  # the checks, now running along the legs
        kids += [SHAPE(RECT(9, 120, 0), FILL(light, 0.8), x=float(x), y=0.0, clip=clip)
                 for x in range(int(hw) + 24, int(ln), 46)]
        kids += [SHAPE(RECT(ln * 2.4, 7, 0), FILL(dark, 0.7), y=float(y), clip=clip) for y in (-14, 6, 26)]
    elif role == "teacher_saree":
        kids += [SHAPE(RECT(16, 120, 0), FILL(GOLD), x=ln - 8, y=0.0, clip=clip)]
    elif role == "villager_f":
        kids += _flowers(col, -hw, ln + 20, -20, FLOOR_H + 10, clip)
    else:  # plain cloth: two soft folds along the legs
        fold = (0.8, 0.78, 0.72) if sum(col) > 2.6 else dark
        kids += [SHAPE(PATH((hw * 0.6, y0), [("C", (ln * 0.4, y0 - 8), (ln * 0.7, y0 + 6), (ln - 14, y0))]),
                       STROKE(4, fold), clip=clip) for y0 in (-10, 14)]
    kids.append(SHAPE(outline, name=clip))
    kids.append(SHAPE(outline, FILL(col), SOFT((0.05, 0.02, 0.15), 0.2, 5, 0, 26), STROKE(7)))
    return NODE("Skirt Floor", *kids, opacity=0.0)


def _skirt(role, S, col, sit=False, run=False):
    """Sarong / saree / redda: a wrap cloth from the waist down, drawn over the legs (Sinhala page roles only).
    Copies: hanging straight (standing, walking), draped over the lap (sitting) and, for men, folded up above
    the knees (running); _draw shows one."""
    leg, hw, seg = S["leg"], S["tw"] / 2, S["seg"]
    r = SKIRT_ROLES[role]
    hem = leg * (0.47 if run else r)
    flare = 1.12 if role == "teacher_saree" else 1.16 if run else 1.06
    if sit:  # the same knee the "L Sit" pose uses
        seat = S["seat"]
        a = math.asin(max(-0.3, min(0.5, (seat - seg - 12) / seg)))
        kx, ky = S["hip"] * 0.5 + seg * math.cos(a), seg * math.sin(a)
        hem = seat - 12 - leg * (1 - r)
        pts = [(-hw + 4, -16), (hw - 4, -16), (kx + 16, ky - 26), (kx + 34, ky + 4), (kx + 34 + 10 * flare, hem),
               (kx - 40, hem), (kx - 40, ky + 26), (-hw + 4, ky + 30)]
        cx = kx - 2
    else:
        pts = [(-hw + 4, -16), (hw - 4, -16), (hw * flare, hem), (-hw * flare, hem)]
        cx = 0.0
    tag = "Skirt Sit" if sit else "Skirt Run" if run else "Skirt"
    clip = f"{tag} Clip"
    outline = PATH(pts[0], [("L", q) for q in pts[1:] + pts[:1]], closed=True)
    if role in ("kandyan_king", "andare") and not sit:  # a wrap with a soft hem that rises toward one side
        lo, hi = hem, hem * 0.86
        outline = PATH((-hw + 2, -16), [("L", (hw - 2, -16)),
                                        ("C", (hw * 1.02, hi * 0.5), (hw * 1.08, hi * 0.85), (hw * 1.06, hi)),
                                        ("C", (hw * 0.4, hi + 10), (-hw * 0.4, lo + 6), (-hw * 1.08, lo)),
                                        ("C", (-hw * 1.1, lo * 0.7), (-hw * 1.02, lo * 0.3), (-hw + 2, -16))],
                       closed=True)
    kids = []
    light = tuple(min(1, c * 1.25 + 0.08) for c in col)
    dark = tuple(c * 0.75 for c in col)
    wide = S["tw"] * 2.4
    if role in ("villager", "elder") and sum(col) > 2.6:  # a plain white sarong: soft folds instead of checks
        kids += [SHAPE(PATH((cx + x, (pts[3][1] if sit else 10)), [("C", (cx + x * 1.2, hem * 0.45),
                                                                          (cx + x * 0.9, hem * 0.75),
                                                                          (cx + x * 1.1, hem - 8))]),
                       STROKE(4, (0.8, 0.78, 0.72)), clip=clip) for x in (-hw * 0.55, -hw * 0.1, hw * 0.4)]
        kids.insert(0, SHAPE(PATH((-hw * 0.5, -10), [("C", (-10, 6), (10, 6), (hw * 0.4, -12))]),
                             STROKE(5, (0.75, 0.73, 0.66))))
    elif role in ("villager", "elder"):  # checked sarong and the knot at the waist
        kids += [SHAPE(RECT(wide, 9, 0), FILL(light, 0.8), y=float(y), clip=clip) for y in range(14, int(hem), 46)]
        kids += [SHAPE(RECT(7, hem + 60, 0), FILL(dark, 0.7), x=float(x), y=hem / 2, clip=clip)
                 for x in range(-int(hw), int(hw + (cx + 60 if sit else 0)) + 1, 40)]
        kids.insert(0, SHAPE(PATH((-hw * 0.5, -10), [("C", (-10, 6), (10, 6), (hw * 0.4, -12))]), STROKE(5, dark)))
    elif role == "teacher_saree":  # pleats in front and a gold border at the hem
        kids += [SHAPE(LINE((cx + x * 0.5, (pts[3][1] if sit else 20)), (cx + x, hem - 10)), STROKE(3, dark))
                 for x in (-24, -8, 8, 24)]
        kids += [SHAPE(RECT(wide, 16, 0), FILL(GOLD), y=hem - 9, clip=clip)]
    elif role in ("kandyan_king", "andare"):  # wrapped cloth: a pleated front panel, gathered folds at the waist
        fold, edge = (0.8, 0.76, 0.68), (0.7, 0.66, 0.58)
        panel_col = (1.0, 0.99, 0.96)
        if role == "andare":  # Andare's wrap takes its own colour
            fold, edge, panel_col = dark, tuple(c * 0.65 for c in col), light
        if sit:
            kids += [SHAPE(PATH((cx + x, pts[3][1]), [("C", (cx + x * 1.2, hem * 0.6), (cx + x, hem * 0.8),
                                                            (cx + x * 1.1, hem - 10))]), STROKE(4, fold))
                     for x in (-24, 0, 22)]
        else:
            lo, hi = hem, hem * 0.86
            # 1) a pleated panel hanging down the front, its hem zig-zagging
            px0, px1 = -hw * 0.42, hw * 0.08
            zig = [(px1, lo - 6), (px1 - 14, lo + 6), (px1 - 28, lo - 4), (px1 - 44, lo + 8), (px1 - 60, lo - 2),
                   (px0, lo + 6)]
            panel = PATH((px0 + 6, -12), [("L", (px1 - 4, -12)), ("C", (px1 + 6, lo * 0.4), (px1 + 2, lo * 0.7), zig[0])]
                         + [("L", q) for q in zig[1:]]
                         + [("C", (px0 - 6, lo * 0.7), (px0 - 2, lo * 0.4), (px0 + 6, -12))], closed=True)
            kids += [SHAPE(PATH((x, 4), [("C", (x - 4, lo * 0.4), (x + 4, lo * 0.7), (x - 2, lo - 4))]),
                           STROKE(3.5, fold)) for x in (px0 + 14, (px0 + px1) / 2, px1 - 14)]
            kids += [SHAPE(panel, FILL(panel_col), SOFT((0.55, 0.5, 0.42), 0.3, 8, 4, 0), STROKE(5))]
            # 2) soft U-shaped folds sweeping across the wrap from the hips
            kids += [SHAPE(PATH((hw * 1.0, y0), [("C", (hw * 0.75, y0 + 70), (hw * 0.3, y0 + 80), (px1, y0 + 46))]),
                           STROKE(4, fold), clip=clip) for y0 in (lo * 0.12, lo * 0.4, lo * 0.66)]
            kids += [SHAPE(PATH((-hw * 1.0, y0), [("C", (-hw * 0.9, y0 + 50), (-hw * 0.7, y0 + 60), (px0, y0 + 40))]),
                           STROKE(4, fold), clip=clip) for y0 in (lo * 0.25, lo * 0.55)]
            kids += [SHAPE(ELL(34, 22), FILL(panel_col), STROKE(4), x=(px0 + px1) / 2, y=-4.0)]  # the knot
    elif role == "villager_f":  # redda: an ankle-length flower-print wrap with a ruffled frill at the waist
        x0 = -hw * 1.2
        x1 = (cx + 80) if sit else hw * 1.2
        if not sit:  # the frill (rali): from the middle of the waist down over one hip, a wavy lower edge
            wave = [(hw * 0.95 - k * hw * 0.28, 70 + (12 if k % 2 else 0) - k * 6) for k in range(7)]
            frill = PATH((-hw * 0.6, -14), [("L", (hw * 0.98, -14)), ("L", (hw * 1.02, 60))]
                         + [("L", q) for q in wave] + [("L", (-hw * 0.6, 4))], closed=True)
            kids += [SHAPE(LINE((x, 0), (x + 4, 52)), STROKE(3, dark)) for x in (-hw * 0.2, hw * 0.2, hw * 0.6)]
            kids += [SHAPE(frill, FILL(light), SOFT(tuple(c * 0.6 for c in col), 0.3, 6, 0, 6), STROKE(5))]
            kids += [SHAPE(LINE((hw * 0.35, -10), (hw * 0.55, hem)), STROKE(3, dark), clip=clip)]
        kids += _flowers(col, x0, x1, 0, hem + 20, clip)
    if run:  # the folded edge: a darker band along the short hem
        kids.insert(0, SHAPE(RECT(S["tw"] * 2.4, 12, 0), FILL(tuple(c * 0.7 for c in col), 0.85), y=hem - 8, clip=clip))
    kids.append(SHAPE(outline, name=clip))
    kids.append(SHAPE(outline, FILL(col), SOFT((0.05, 0.02, 0.15), 0.2, 5, 34, 0), STROKE(7)))
    return NODE(tag, *kids, opacity=1.0 if not (sit or run) else 0.0)


def _mouths(hair_dark):
    red = (FILL(MOUTH), STROKE(5))
    out = []

    def open_mouth(name, rx, ry, tongue=True, teeth=False, tongue_up=False):
        kids = []
        inner = f"{name} Inner"
        if teeth:
            kids.append(SHAPE(RECT(2 * rx, ry * 0.55, 0), FILL(WHITE), y=-ry + ry * 0.27, clip=inner))
        if tongue:
            ty = -ry * 0.15 if tongue_up else ry * 0.75
            kids.append(SHAPE(ELL(rx * 1.4, ry * 0.9), FILL(TONGUE), y=ty, clip=inner))
        kids.append(SHAPE(ELL(2 * rx, 2 * ry), *red, name=f"{name} Lips"))
        kids.append(SHAPE(ELL(max(2.0, 2 * rx - 6), max(2.0, 2 * ry - 6)), name=inner))  # clip only, not drawn
        return NODE(name, *kids)

    out.append(NODE("V MBP", SHAPE(PATH((-17, 1), [("C", (-6, -3), (6, -3), (17, 1))]), STROKE(8))))
    out.append(open_mouth("V AI", 20, 21))
    out.append(open_mouth("V E", 27, 11, tongue=False, teeth=True))
    out.append(open_mouth("V O", 14, 18))
    out.append(open_mouth("V UW", 9, 10, tongue=False))
    out.append(open_mouth("V FV", 22, 8, tongue=False, teeth=True))
    out.append(open_mouth("V LTH", 18, 15, tongue_up=True))
    out.append(open_mouth("V Wide", 28, 22, teeth=True))
    out.append(open_mouth("V Small", 12, 7, tongue=False))
    # the classic Toon Twist emotion mouths
    out.append(NODE("M Neutral", SHAPE(LINE((-16, 0), (16, 0)), STROKE(7))))
    out.append(NODE("M Happy", SHAPE(PATH((-26, -6), [("C", (-16, 22), (16, 22), (26, -6))], closed=True), *red)))
    out.append(NODE("M Shocked", SHAPE(ELL(22, 32), *red, y=4.0)))
    out.append(NODE("M Sad", SHAPE(PATH(*ARC(0, 18, 18, PI * 1.2, PI * 1.8)), STROKE(7))))
    out.append(NODE("M Nervous", SHAPE(LINE(*[(-22 + i * 11, 4 if i % 2 else -4) for i in range(5)]), STROKE(6))))
    out.append(NODE("M Smug", SHAPE(LINE((-18, 2), (8, 2), (20, -8)), STROKE(7))))
    out.append(NODE("M Cry", SHAPE(PATH((-22, 10), [("C", (-12, -10), (12, -10), (22, 10)),
                                                    ("C", (8, 4), (-8, 4), (-22, 10))], closed=True), *red)))
    return SOLO("Mouth", "M Neutral", *out, x=-1.0, y=R * 0.47)


def _eye(p, side, beauty=False, lashes=False):
    shine = [SHAPE(ELL(7, 8), FILL(WHITE), x=-0.5, y=-4.0)] if beauty else []
    open_ = NODE(f"{p} Open", *shine, SHAPE(ELL(18 if not beauty else 20, 26 if not beauty else 28), FILL(INK), x=3.0, y=3.0))
    happy = NODE(f"{p} Happy", SHAPE(PATH(*ARC(0, 6, 14, PI * 1.1, PI * 1.9)), STROKE(8)))
    shocked = NODE(f"{p} Shocked", SHAPE(ELL(14, 14), FILL(INK), x=4.0), SHAPE(ELL(44, 44), FILL(WHITE), STROKE(6)))
    closed = NODE(f"{p} Closed", SHAPE(LINE((-15, 0), (15, 0)), STROKE(7)))
    cry = NODE(f"{p} Cry", SHAPE(PATH(*ARC(0, -2, 14, PI * 0.15, PI * 0.85)), STROKE(8)))
    lid = NODE(f"{p} Lid", SHAPE(LINE((-17, 0), (17, 0)), STROKE(8)), y=-3.0, opacity=0.0)
    extra = [NODE(f"{p} Lashes", *[SHAPE(LINE((side * (8 + 6 * k), -12 - 2 * k), (side * (16 + 7 * k), -22 + 3 * k)),
                                         STROKE(5)) for k in range(2)])] if lashes else []
    return NODE(f"{p} Eye", lid, *extra, SOLO(f"{p} Eye Shapes", f"{p} Open", open_, happy, shocked, closed, cry),
                x=side * R * 0.36, y=-R * 0.02)


def _brow(p, side, col=INK, thick=10):
    line_ = NODE(f"{p} Brow Line", SHAPE(RECT(50 + thick, thick, thick / 2), FILL(col),
                                         *([STROKE(4)] if col != INK else [])))
    arc = NODE(f"{p} Brow Arc", SHAPE(PATH(*ARC(0, 2, 22, PI * 1.15, PI * 1.85)), STROKE(thick, col)),
               *([SHAPE(PATH(*ARC(0, 2, 22, PI * 1.15, PI * 1.85)), STROKE(thick + 8))] if col != INK else []))
    return NODE(f"{p} Brow", SOLO(f"{p} Brow Shapes", f"{p} Brow Line", line_, arc),
                x=side * R * 0.36, y=-R * 0.02 - R * 0.38)


def _drop(name, x, y, a=0.9):
    d = PATH((0, -12), [("C", (7, 0), (6, 8), (0, 8)), ("C", (-6, 8), (-7, 0), (0, -12))], closed=True)
    return NODE(name, SHAPE(d, FILL(TEAR, a)), x=x, y=y)


GOLD, STEEL, RED, NAVY = (0.96, 0.78, 0.25), (0.78, 0.81, 0.87), (0.82, 0.22, 0.2), (0.13, 0.17, 0.33)


def _star(r, col, x, y, line=3):
    pts = [(r * (1 if k % 2 == 0 else 0.45) * math.sin(k * PI / 5), -r * (1 if k % 2 == 0 else 0.45) * math.cos(k * PI / 5))
           for k in range(10)]
    return SHAPE(PATH(pts[0], [("L", q) for q in pts[1:] + pts[:1]], closed=True), FILL(col), STROKE(line), x=float(x), y=float(y))


def _poly(pts, col, line=0, **kw):
    paints = (FILL(col),) + ((STROKE(line),) if line else ())
    return SHAPE(PATH(pts[0], [("L", q) for q in pts[1:] + pts[:1]], closed=True), *paints, clip="Torso Clip", **kw)


def _band(tw, y0, y1, col):
    return SHAPE(RECT(tw + 20, y1 - y0, 0), FILL(col), y=(y0 + y1) / 2.0, clip="Torso Clip")


def _costume(role, S, shirt, pants=None, pretty=False):
    """(torso details, face details) for a job. Torso space: x from -hw to hw, y from -150 (neck) to 8 (hips).
    The first shape is the one on top."""
    tw = S["tw"]
    hw = tw / 2
    dot = lambda x, y, col=GOLD, d=11: SHAPE(ELL(d, d), FILL(col), STROKE(2.5), x=float(x), y=float(y))
    T, F = [], []
    if role == "police":
        shield = [(0, -15), (12, -10), (11, 5), (0, 15), (-11, 5), (-12, -10)]
        T += [SHAPE(PATH(shield[0], [("L", q) for q in shield[1:] + shield[:1]], closed=True), FILL(GOLD), STROKE(3),
                    x=hw * 0.48, y=-96.0)]
        T += [dot(0, y) for y in (-112, -78, -44)]
        T += [SHAPE(RECT(30, 9, 3), FILL(GOLD), STROKE(2.5), x=sd * hw * 0.62, y=-136.0, clip="Torso Clip") for sd in (-1, 1)]
        T += [_poly([(0, -150), (5, -150), (5, -18), (-5, -18), (-5, -150)], tuple(c * 0.7 for c in shirt))]
        T += [SHAPE(RECT(34, 26, 4), STROKE(3, NAVY, 0.7), x=-hw * 0.48, y=-92.0)]
    elif role == "sheriff":
        vest = (0.45, 0.28, 0.15)
        T += [_star(15, GOLD, -hw * 0.52, -92)]
        T += [SHAPE(ELL(5, 5), FILL(WHITE), x=float(x), y=-128.0 + abs(x) * 0.5) for x in (-16, 0, 16)]
        T += [_poly([(-hw * 0.62, -150), (hw * 0.62, -150), (0, -104)], RED, 4)]
        T += [_poly([(sd * 6, -150), (sd * (hw + 8), -150), (sd * (hw + 8), 10), (sd * 22, 10)], vest, 4) for sd in (-1, 1)]
    elif role == "doctor":
        T += [SHAPE(ELL(17, 17), FILL(STEEL), STROKE(3), x=24.0, y=-66.0)]
        T += [SHAPE(PATH((-24, -150), [("C", (-26, -96), (24, -112), (24, -72))]), STROKE(5, (0.2, 0.22, 0.3)))]
        T += [SHAPE(RECT(16, 5, 1), FILL(RED), x=-hw * 0.56, y=-52.0), SHAPE(RECT(5, 16, 1), FILL(RED), x=-hw * 0.56, y=-52.0),
              SHAPE(RECT(30, 30, 4), FILL(WHITE), STROKE(3), x=-hw * 0.56, y=-52.0)]
    elif role == "chef":
        T += [dot(sd * 17, y, (0.25, 0.25, 0.3), 9) for sd in (-1, 1) for y in (-98, -68, -38)]
        T += [_poly([(-hw * 0.55, -150), (hw * 0.55, -150), (0, -112)], RED, 4)]
        T += [SHAPE(LINE((0, -110), (0, 0)), STROKE(3, (0.6, 0.6, 0.68)))]
    elif role == "king":
        T += [SHAPE(ELL(24, 24), FILL(GOLD), STROKE(3), y=-62.0), SHAPE(ELL(10, 10), FILL(RED), y=-62.0)]
        T.insert(0, SHAPE(ELL(10, 10), FILL(RED), y=-62.0))
        T += [SHAPE(PATH((-hw * 0.6, -116), [("C", (-20, -70), (20, -70), (hw * 0.6, -116))]), STROKE(5, GOLD))]
        T += [SHAPE(ELL(6, 9), FILL(INK), x=float(x), y=-128.0 + (k % 2) * 6, clip="Torso Clip") for k, x in enumerate(range(-60, 61, 20))]
        T += [_band(tw, -152, -112, (0.98, 0.97, 0.94)), SHAPE(LINE((-hw, -112), (hw, -112)), STROKE(4))]
    elif role == "knight":
        cross = [(-6, -30), (6, -30), (6, -10), (24, -10), (24, 2), (6, 2), (6, 32), (-6, 32), (-6, 2), (-24, 2), (-24, -10), (-6, -10)]
        T += [SHAPE(PATH(cross[0], [("L", q) for q in cross[1:] + cross[:1]], closed=True), FILL(RED), STROKE(2.5), y=-80.0)]
        T += [SHAPE(PATH((-hw * 0.72, -126), [("L", (hw * 0.72, -126)), ("C", (hw * 0.72, -60), (20, -28), (0, -20)),
                                             ("C", (-20, -28), (-hw * 0.72, -60), (-hw * 0.72, -126))], closed=True),
                    FILL((0.9, 0.92, 0.96)), STROKE(4))]
        T += [dot(sd * hw * 0.78, y, STEEL, 8) for sd in (-1, 1) for y in (-40, -22)]
    elif role == "business":
        dark = (0.12, 0.14, 0.22)
        tie = [(0, -148), (10, -134), (7, -74), (0, -58), (-7, -74), (-10, -134)]
        T += [SHAPE(PATH(tie[0], [("L", q) for q in tie[1:] + tie[:1]], closed=True), FILL(RED), STROKE(3))]
        T += [_poly([(sd * 26, -150), (sd * 58, -150), (sd * 30, -84)], dark, 3) for sd in (-1, 1)]
        T += [SHAPE(RECT(22, 5, 1), FILL(WHITE), x=-hw * 0.6, y=-84.0)]
    elif role == "farmer":
        blue = (0.25, 0.44, 0.71)
        T += [dot(sd * hw * 0.34, -92) for sd in (-1, 1)]
        T += [SHAPE(RECT(30, 22, 3), STROKE(3, NAVY, 0.6), y=-62.0)]
        T += [SHAPE(RECT(tw * 0.58, 78, 8), FILL(blue), STROKE(4), y=-64.0)]
        T += [SHAPE(LINE((sd * hw * 0.34, -98), (sd * hw * 0.5, -150)), STROKE(13, blue), clip="Torso Clip") for sd in (-1, 1)]
        T += [_band(tw, -30, 12, blue)]
    elif role in ("robber", "pirate"):
        col = INK if role == "robber" else RED
        T += [_band(tw, y, y + 15, col) for y in range(-138, 0, 32)]
        if role == "robber":
            F += [("back", SHAPE(ELL(42, 46), FILL(WHITE), x=sd * R * 0.36, y=-R * 0.02)) for sd in (-1, 1)]
            F += [("back", SHAPE(RECT(R * 1.9, 52, 20), FILL(INK), y=-R * 0.02, clip="Head Clip"))]
        else:
            F += [("front", SHAPE(ELL(50, 50), FILL(INK), x=R * 0.36, y=-R * 0.02)),
                  ("front", SHAPE(LINE((-R * 1.0, -R * 0.42), (R * 1.0, R * 0.18)), STROKE(6), clip="Head Clip"))]
            T.insert(0, SHAPE(RECT(tw + 20, 16, 0), FILL((0.95, 0.75, 0.2)), y=-22.0, clip="Torso Clip"))
    elif role == "firefighter":
        lime = (0.82, 0.95, 0.3)
        T += [SHAPE(RECT(tw + 20, 5, 0), FILL(STEEL), y=float(y), clip="Torso Clip") for y in (-64, -22)]
        T += [_band(tw, -72, -56, lime), _band(tw, -30, -14, lime)]
        T += [dot(0, y, (0.2, 0.2, 0.25), 10) for y in (-112, -92)]
        T += [SHAPE(LINE((0, -150), (0, 0)), STROKE(3, (0.5, 0.36, 0.1)))]
    elif role in ("villager", "elder"):  # banian (or long shirt) over a sarong
        T += [SHAPE(PATH((-hw * 0.5, -150), [("C", (-hw * 0.4, -112), (hw * 0.4, -112), (hw * 0.5, -150))]),
                    STROKE(4, (0.3, 0.3, 0.38)), clip="Torso Clip")]
        if role == "elder":  # a cloth over the left shoulder, across the chest
            T.insert(0, _poly([(-hw - 10, -150), (-hw + 40, -150), (hw + 10, -20), (hw + 10, 20), (hw - 30, 20)],
                              (0.97, 0.93, 0.8), 4))
            T.insert(0, SHAPE(LINE((-hw + 14, -150), (hw + 10, 4)), STROKE(3, (0.85, 0.6, 0.2)), clip="Torso Clip"))
    elif role == "villager_f":  # hatte: a fitted flower-print blouse, round neck, short puffed sleeves
        T += [SHAPE(PATH((-hw * 0.45, -150), [("C", (-hw * 0.3, -116), (hw * 0.3, -116), (hw * 0.45, -150))]),
                    STROKE(4, (0.3, 0.3, 0.38)), clip="Torso Clip")]
        T += _flowers(shirt, -hw - 10, hw + 10, -140, -10, "Torso Clip", step=38, size=0.85)
        for sd in (-1, 1):  # short puffed sleeves with the same print (print on top, then the sleeve, then its clip)
            cx, cy = sd * hw * 0.94, -122.0
            T[0:0] = (_flowers(shirt, cx - 40, cx + 40, cy - 34, cy + 34, f"Sleeve Clip {sd}", step=26, size=0.75)
                      + [SHAPE(ELL(68, 62), FILL(shirt), SOFT((0.3, 0.1, 0.2), 0.25, 6, 0, 6), STROKE(5), x=cx, y=cy),
                         SHAPE(ELL(64, 58), name=f"Sleeve Clip {sd}", x=cx, y=cy)])
        if pretty:  # a fine gold chain with a small pendant
            T[0:0] = [SHAPE(ELL(14, 16), FILL(GOLD), STROKE(3), y=-118.0),
                      SHAPE(PATH((-hw * 0.4, -150), [("C", (-hw * 0.3, -128), (-12, -122), (0, -124)),
                                                     ("C", (12, -122), (hw * 0.3, -128), (hw * 0.4, -150))]),
                            STROKE(4, GOLD))]
    elif role == "retro":  # 80s Sri Lankan style: a geometric-print short-sleeved shirt, open collar, a gold chain
        teal, maroon, navy = (0.18, 0.5, 0.53), (0.64, 0.23, 0.32), (0.17, 0.24, 0.42)
        prints = []
        for j, y in enumerate(range(-160, 0, 26)):
            for i, x in enumerate(range(-int(hw) - 30, int(hw) + 30, 26)):
                if (i * 7 + j * 3) % 5 != 0:  # dense shards in three colours
                    x0 = x + (13 if j % 2 else 0)
                    k = 1 if (i + j) % 2 else -1
                    prints.append(SHAPE(PATH((x0, y), [("L", (x0 + 30 * k, y + 14)), ("L", (x0 + 6 * k, y + 34))],
                                             closed=True),
                                        FILL((teal, maroon, navy)[(i + 2 * j) % 3]), clip="Torso Clip"))
        T += prints
        T[0:0] = [SHAPE(PATH((-hw * 0.32, -150), [("C", (-hw * 0.25, -120), (-10, -104), (0, -98)),
                                                  ("C", (10, -104), (hw * 0.25, -120), (hw * 0.32, -150))]),
                        STROKE(5, (0.96, 0.78, 0.25)))]  # the gold chain
        T[0:0] = [_poly([(sd * 4, -150), (sd * hw * 0.5, -152), (sd * hw * 0.42, -120), (sd * 6, -112)],
                        tuple(min(1, c * 1.05) for c in shirt), 4) for sd in (-1, 1)]  # the open collar
        T[0:0] = [SHAPE(RECT(30, 34, 4), STROKE(3, (0.45, 0.4, 0.4)), x=hw * 0.45, y=-96.0)]  # pocket
        for sd in (-1, 1):  # short sleeves
            T += [SHAPE(RECT(70, 62, 22), FILL(shirt), SOFT((0.2, 0.2, 0.3), 0.25, 6, 0, 6), STROKE(5),
                        x=sd * hw * 0.98, y=-124.0)]
    elif role == "teacher":  # long-sleeved shirt, collar, a pen in the pocket
        T += [SHAPE(RECT(9, 30, 3), FILL((0.15, 0.3, 0.75)), STROKE(2.5), x=-hw * 0.5, y=-104.0)]
        T += [SHAPE(RECT(34, 30, 4), STROKE(3, (0.3, 0.3, 0.38), 0.7), x=-hw * 0.5, y=-90.0)]
        T += [_poly([(sd * 2, -150), (sd * 28, -150), (sd * 22, -128), (sd * 2, -136)], tuple(c * 0.9 for c in shirt), 3)
              for sd in (-1, 1)]
        T += [dot(0, y, (0.95, 0.95, 0.95), 8) for y in (-112, -80, -48)]
    elif role == "kandyan_king":  # Kandyan royal dress: red tunic with gold dots, standing collar, gold straps to a
        # round gold plate over the belly, a wide patterned gold belt, big puffed shoulders with circle ornaments
        T += [SHAPE(ELL(7, 7), FILL(GOLD), x=float(x + (12 if (y // 24) % 2 else 0)), y=float(y), clip="Torso Clip")
              for y in range(-140, -20, 24) for x in range(-int(hw) - 12, int(hw) + 12, 24)]
        plate = [SHAPE(ELL(r, r * 0.72), *([FILL(GOLD), SOFT((0.6, 0.4, 0.05), 0.45, 6, 0, 6)] if r == 112 else []),
                       STROKE(4 if r == 112 else 3, INK if r == 112 else (0.7, 0.5, 0.1)), y=-34.0)
                 for r in (112, 84, 56)]
        plate += [SHAPE(ELL(7, 7), FILL((0.72, 0.5, 0.1)), x=math.cos(a) * 42, y=-34.0 + math.sin(a) * 30)
                  for a in (k * PI / 6 for k in range(12))]
        belt = [SHAPE(RECT(tw + 8, 30, 6), FILL(GOLD), SOFT((0.6, 0.4, 0.05), 0.4, 4, 0, 4), STROKE(4), y=-8.0)]
        belt += [SHAPE(RECT(16, 12, 3), FILL((0.72, 0.5, 0.1)), x=float(x), y=-8.0)
                 for x in range(-int(hw) + 14, int(hw) - 10, 34) if abs(x) > 40]
        buckle = [SHAPE(ELL(16, 16), FILL(RED), y=-8.0),
                  SHAPE(ELL(48, 44), FILL(GOLD), SOFT((0.6, 0.4, 0.05), 0.5, 4, 0, 4), STROKE(4), y=-8.0)]
        straps = [SHAPE(LINE((sd * hw * 0.42, -150), (sd * 18, -58)), STROKE(7, GOLD)) for sd in (-1, 1)]
        straps += [SHAPE(LINE((sd * hw * 0.42, -150), (sd * 18, -58)), STROKE(11)) for sd in (-1, 1)]
        collar = [SHAPE(RECT(70, 20, 6), FILL(RED), STROKE(4), y=-150.0),
                  SHAPE(LINE((-30, -150), (30, -150)), STROKE(3, GOLD))]
        medal = [SHAPE(ELL(12, 12), FILL(RED), y=-104.0), SHAPE(ELL(30, 30), FILL(GOLD), STROKE(4), y=-104.0)]
        puffs = []
        for sd in (-1, 1):  # puffed shoulders: rounded, with a ring of dots and rings like the old royal jackets
            cx, cy = sd * hw * 0.96, -112.0
            puffs += [SHAPE(ELL(10, 10), FILL(GOLD), x=cx, y=cy)]
            puffs += [SHAPE(ELL(7, 7), FILL(GOLD), x=cx + math.cos(a) * 30, y=cy + math.sin(a) * 30)
                      for a in (k * PI / 6 for k in range(12))]
            puffs += [SHAPE(ELL(r, r), STROKE(4, GOLD), x=cx, y=cy) for r in (26, 78)]
            puffs += [SHAPE(RECT(96, 108, 40), FILL(shirt), SOFT((0.3, 0.05, 0.05), 0.35, 8, 0, 8), STROKE(6),
                            x=cx, y=cy + 4)]
        T[0:0] = buckle + belt + medal + plate + straps + collar + puffs
    elif role == "andare":  # the old court jacket: standing collar, a row of buttons, puffed sleeve tops, a waist sash
        sash = (0.97, 0.94, 0.86)
        T[0:0] = [SHAPE(ELL(12, 12), FILL(sash), STROKE(3), y=float(y)) for y in (-136, -112, -88, -64, -40)]
        T[0:0] = [SHAPE(LINE((0, -146), (0, -26)), STROKE(4, tuple(c * 0.7 for c in shirt)))]
        T[0:0] = [SHAPE(RECT(tw + 8, 34, 8), FILL(sash), SOFT((0.5, 0.45, 0.35), 0.35, 4, 0, 4), STROKE(4), y=-12.0),
                  SHAPE(LINE((-hw + 6, -14), (hw - 6, -10)), STROKE(3, (0.75, 0.7, 0.6)))]
        T.insert(0, SHAPE(RECT(64, 18, 6), FILL(shirt), STROKE(4), y=-150.0))
        for sd in (-1, 1):  # puffed (gathered) sleeve tops
            cx, cy = sd * hw * 0.96, -116.0
            T += [SHAPE(PATH((cx - 20, cy - 34), [("C", (cx - 8, cy), (cx - 8, cy + 20), (cx - 18, cy + 40))]),
                        STROKE(3, tuple(c * 0.7 for c in shirt))),
                  SHAPE(PATH((cx + 14, cy - 36), [("C", (cx + 26, cy), (cx + 24, cy + 20), (cx + 14, cy + 40))]),
                        STROKE(3, tuple(c * 0.7 for c in shirt))),
                  SHAPE(RECT(84, 96, 38), FILL(shirt), SOFT((0.3, 0.2, 0.05), 0.3, 8, 0, 8), STROKE(6), x=cx, y=cy)]
    elif role == "teacher_saree":  # saree: a neat blouse with short sleeves, the pallu across the chest with a gold
        saree = pants or SAREE["col"]  # border, pleated at the shoulder; a fine gold chain when "pretty"
        pallu = [(-hw - 10, -150), (-hw + 34, -150), (hw + 10, -46), (hw + 10, 20), (hw - 24, 20)]
        T[0:0] = [SHAPE(LINE((-hw + 30, -150), (hw + 10, -44)), STROKE(9, GOLD), clip="Torso Clip"),
                  SHAPE(LINE((-hw + 4, -146), (hw - 6, -20)), STROKE(3, tuple(c * 0.75 for c in saree)), clip="Torso Clip"),
                  SHAPE(LINE((-hw + 16, -148), (hw + 2, -32)), STROKE(3, tuple(c * 0.75 for c in saree)), clip="Torso Clip"),
                  _poly(pallu, saree, 4)]
        if pretty:
            T[0:0] = [SHAPE(ELL(14, 16), FILL(GOLD), STROKE(3), x=hw * 0.18, y=-120.0),
                      SHAPE(PATH((-hw * 0.38, -150), [("C", (-hw * 0.25, -126), (hw * 0.05, -120), (hw * 0.18, -124)),
                                                      ("C", (hw * 0.3, -128), (hw * 0.38, -140), (hw * 0.42, -150))]),
                            STROKE(4, GOLD))]
        for sd in (-1, 1):  # short, neat blouse sleeves
            T += [SHAPE(RECT(60, 56, 22), FILL(shirt), SOFT((0.2, 0.2, 0.3), 0.25, 6, 0, 6), STROKE(5),
                        x=sd * hw * 0.97, y=-124.0)]
    elif role == "judge":
        T += [_poly([(sd * 2, -150), (sd * 24, -150), (sd * 20, -92), (sd * 2, -100)], (0.98, 0.98, 1.0), 3) for sd in (-1, 1)]
        T += [SHAPE(PATH((-hw * 0.75, -40), [("C", (-20, -10), (20, -10), (hw * 0.75, -40))]), STROKE(4, (0.3, 0.3, 0.38)))]
    return T, F


def rig_xml(look):
    _Names.n = 0
    S = spec(look)
    shirt = cb.hex_rgb(look.get("shirt"), (0.85, 0.3, 0.25))
    pants = cb.hex_rgb(look.get("pants"), (0.22, 0.21, 0.3))
    jacket = cb.hex_rgb(look["jacket"]) if look.get("jacket") else None
    hair = cb.hex_rgb(look.get("hair_color"), (0.25, 0.18, 0.12))
    arm_col = tuple(c * 0.55 for c in (jacket or shirt))
    hair_style = look.get("hair", "none")
    beauty = bool(look.get("beauty"))  # the Sinhala page's warmer look: skin tone, ears, cheeks, shiny eyes
    skin = cb.hex_rgb(look.get("skin"), (0.85, 0.66, 0.5)) if beauty else None
    bare = beauty and look.get("role") in ("villager", "villager_f", "teacher_saree", "retro")  # bare arms
    if bare:
        arm_col = tuple(c * 0.92 for c in skin)
    if beauty and jacket and sum(jacket) < 0.6:  # a black coat: sleeves a shade lighter than the black hands
        arm_col = tuple(min(1, c + 0.13) for c in jacket)
    if look.get("role") == "andare":  # long sleeves of the jacket
        arm_col = tuple(c * 0.8 for c in shirt)
    leg_col = skin if beauty and look.get("role") in SKIRT_ROLES else pants
    if look.get("role") == "kandyan_king":  # red trousers under the white wrap
        leg_col = (0.7, 0.13, 0.16)

    # ---- face (it shifts toward the way the character looks; centred when facing the camera)
    face_kids = []
    sage = look.get("beard") in (True, "long")  # an old sage: long white beard, big moustache, bushy white brows, big nose
    if look.get("glasses"):
        frame, size = (11, 66) if sage else (6, 54)
        lens = (FILL((0.8, 0.9, 1.0), 0.25), STROKE(frame))
        face_kids.append(NODE("Glasses", SHAPE(LINE((-12, -4), (12, -4)), STROKE(frame)),
                              SHAPE(ELL(size, size), *lens, x=-R * 0.36), SHAPE(ELL(size, size), *lens, x=R * 0.36)))
    if sage:
        white = cb.hex_rgb(look.get("hair_color"), (0.95, 0.95, 0.95))
        nose_col = tuple(c * 0.9 for c in skin) if skin else (0.93, 0.93, 0.98)
        face_kids.append(SHAPE(ELL(46, 40), FILL(nose_col), SOFT(tuple(c * 0.75 for c in nose_col), 0.6, 8, 0, 6),
                               STROKE(6), x=0.0, y=R * 0.16))
        tuft = lambda sd: PATH((sd * 4, 2), [("C", (sd * 40, -26), (sd * 84, -6), (sd * 96, 26)),
                                             ("C", (sd * 74, 18), (sd * 60, 30), (sd * 40, 22)),
                                             ("C", (sd * 26, 18), (sd * 12, 16), (sd * 4, 12))], closed=True)
        face_kids.append(NODE("Mustache", *[SHAPE(tuft(sd), FILL(white), SOFT((0.72, 0.74, 0.82), 0.5, 6, 0, 8),
                                                  STROKE(6)) for sd in (-1, 1)], x=-1.0, y=R * 0.3))
    if look.get("mustache") and not sage:
        mcol = hair if hair_style != "none" else (0.2, 0.17, 0.17)
        lobes = [SHAPE(PATH((0, -4), [("C", (sd * 20, -18), (sd * 50, -8), (sd * 54, 16)),
                                      ("C", (sd * 40, 6), (sd * 18, 12), (0, 8))], closed=True), FILL(mcol))
                 for sd in (-1, 1)]
        face_kids.append(NODE("Mustache", *lobes, x=-1.0, y=R * 0.3))
    face_kids.append(_mouths(hair))
    if sage:  # the long beard hangs from under the mouth over the chest, with flowing strands
        b = PATH((-R * 0.62, R * 0.28), [("C", (-R * 0.72, R * 0.9), (-R * 0.5, R * 1.6), (-R * 0.08, R * 2.35)),
                                          ("L", (0, R * 2.5)), ("L", (R * 0.08, R * 2.35)),
                                          ("C", (R * 0.5, R * 1.6), (R * 0.72, R * 0.9), (R * 0.62, R * 0.28)),
                                          ("C", (R * 0.4, R * 0.66), (-R * 0.4, R * 0.66), (-R * 0.62, R * 0.28))],
                 closed=True)
        strands = [SHAPE(PATH((x, R * 0.75), [("C", (x * 1.1, R * 1.2), (x * 0.7, R * 1.7), (x * 0.35, R * 2.15))]),
                         STROKE(4, (0.74, 0.76, 0.84))) for x in (-R * 0.4, -R * 0.15, R * 0.15, R * 0.4)]
        face_kids.append(NODE("Beard", *strands, SHAPE(b, FILL(white), SOFT((0.72, 0.74, 0.82), 0.7, 14, 0, 10),
                                                      STROKE(7))))
    streams = [SHAPE(PATH((sd * R * 0.36 - 6, 8), [("C", (sd * R * 0.36 - 10, R * 0.4), (sd * R * 0.36 + 8, R * 0.6),
                                                        (sd * R * 0.36, R * 0.85))]), STROKE(10, TEAR, 0.85))
               for sd in (-1, 1)]
    drops = [_drop(f"Drop {i}", sd * R * 0.36, R * 0.85) for i, sd in enumerate((-1, -1, 1, 1))]
    face_kids.append(NODE("Tears", *drops, *streams, opacity=0.0))
    costume, face_extra = _costume(look.get("role"), S, cb.hex_rgb(look.get("jacket") or look.get("shirt"), (0.5, 0.5, 0.5)),
                                   pants, bool(look.get("pretty")))
    face_kids = [sh for where, sh in face_extra if where == "front"] + face_kids
    lashes = beauty and look.get("gender") == "female"
    bcol, bthick = ((cb.hex_rgb(look.get("hair_color"), (0.95, 0.95, 0.95)), 20) if sage
                    else (INK, 15) if look.get("beard") == "short"  # a king's strong dark brows
                    else (INK, 7) if look.get("pretty") else (INK, 10))  # fine, arched brows
    face_kids += [_brow("L", -1, bcol, bthick), _brow("R", 1, bcol, bthick),
                  _eye("L", -1, beauty, lashes), _eye("R", 1, beauty, lashes)]
    beard_kids = []  # the king's beard is fixed to the HEAD (not the face, which slides sideways), so the
    if look.get("beard") == "short":  # sideburns always hug the head's edge with no skin showing outside them
        bc = cb.hex_rgb(look.get("hair_color"), (0.12, 0.1, 0.1))
        # sideburns from under the crown down the cheeks, joining a full, neatly shaped beard with a pointed chin
        jaw = PATH((-R * 0.92, -R * 0.46), [("C", (-R * 1.06, R * 0.2), (-R * 0.84, R * 0.82), (-R * 0.3, R * 1.02)),
                                            ("L", (0, R * 1.16)), ("L", (R * 0.3, R * 1.02)),
                                            ("C", (R * 0.84, R * 0.82), (R * 1.06, R * 0.2), (R * 0.92, -R * 0.46)),
                                           ("L", (R * 0.8, -R * 0.46)),
                                           ("C", (R * 0.8, R * 0.1), (R * 0.7, R * 0.36), (R * 0.44, R * 0.6)),
                                           ("C", (R * 0.24, R * 0.74), (-R * 0.24, R * 0.74), (-R * 0.44, R * 0.6)),
                                           ("C", (-R * 0.7, R * 0.36), (-R * 0.8, R * 0.1), (-R * 0.8, -R * 0.46))],
                   closed=True)
        beard_kids.append(NODE("Beard Hair", *[SHAPE(PATH((x, R * 0.78), [("L", (x * 0.8, R * 0.98))]),
                                                     STROKE(3, (0.32, 0.26, 0.24))) for x in (-R * 0.3, 0, R * 0.3)]))
        beard_kids.append(SHAPE(jaw, FILL(bc), STROKE(5)))
    if look.get("beard") == "goatee":  # a pointed beard from the lower cheeks to the chin (Andare, like his statue)
        bc = cb.hex_rgb(look.get("hair_color"), (0.12, 0.1, 0.1))
        g = PATH((-R * 0.7, R * 0.3), [("C", (-R * 0.72, R * 0.8), (-R * 0.32, R * 1.0), (0, R * 1.3)),
                                       ("C", (R * 0.32, R * 1.0), (R * 0.72, R * 0.8), (R * 0.7, R * 0.3)),
                                       ("C", (R * 0.56, R * 0.5), (R * 0.34, R * 0.66), (0, R * 0.68)),
                                       ("C", (-R * 0.34, R * 0.66), (-R * 0.56, R * 0.5), (-R * 0.7, R * 0.3))],
                 closed=True)
        beard_kids.append(NODE("Beard Hair", *[SHAPE(PATH((x, R * 0.8), [("L", (x * 0.6, R * 1.08))]),
                                                     STROKE(3, (0.32, 0.26, 0.24))) for x in (-R * 0.25, 0, R * 0.25)]))
        beard_kids.append(SHAPE(g, FILL(bc), STROKE(5)))
    if beauty and not sage and look.get("beard") not in ("short", "goatee"):  # rosy cheeks, a small nose (not on bearded kings)
        face_kids += [SHAPE(ELL(40, 24), FILL((0.95, 0.45, 0.45), 0.32), x=sd * R * 0.52, y=R * 0.26) for sd in (-1, 1)]
        face_kids.insert(0, SHAPE(PATH((-6, R * 0.1), [("C", (-2, R * 0.2), (6, R * 0.2), (8, R * 0.13))]),
                                  STROKE(5, tuple(c * 0.6 for c in skin))))
    face_kids += [sh for where, sh in face_extra if where == "back"]
    face = NODE("Face", *face_kids, x=R * 0.13)

    # ---- head: features, hair, light and shade, the round head itself, hair behind it
    sweat = NODE("Sweat", SHAPE(PATH((0, -26), [("C", (16, 0), (14, 16), (0, 16)), ("C", (-14, 16), (-16, 0), (0, -26))],
                                     closed=True), FILL(TEAR), STROKE(4)), x=-R * 0.55, y=-R * 0.15, opacity=0.0)
    head_kids = [SHAPE(ELL(2 * (R - 5), 2 * (R - 5)), SOFT((0.95, 0.2, 0.2), 0.38, 40, 0, 80), name="Angry Tint",
                       opacity=0.0), face, sweat, *beard_kids]
    if hair_style in ("short", "long", "bun", "plait"):
        cap = PATH((-R, -0.35 * R), [("C", (-0.4 * R, -0.55 * R), (0.2 * R, -0.38 * R), (R, -0.5 * R)),
                                     ("L", (R * 1.1, -R * 1.1)), ("L", (-R * 1.1, -R * 1.1))], closed=True)
        if beauty and hair_style in ("long", "bun", "plait"):  # a centre parting, hair framing the face
            cap = PATH((-R, 0.1 * R), [("C", (-0.7 * R, -0.5 * R), (-0.2 * R, -0.55 * R), (0, -0.62 * R)),
                                       ("C", (0.2 * R, -0.55 * R), (0.7 * R, -0.5 * R), (R, 0.1 * R)),
                                       ("L", (R * 1.1, -R * 1.1)), ("L", (-R * 1.1, -R * 1.1))], closed=True)
        head_kids.append(SHAPE(cap, FILL(hair), name="Hair Cap", clip="Head Clip"))
    if hair_style == "curly":  # big 80s curls on top, a curly fringe over the forehead
        head_kids.append(SHAPE(PATH((-R, -0.3 * R), [("C", (-0.6 * R, -0.5 * R), (0.6 * R, -0.5 * R), (R, -0.3 * R)),
                                                    ("L", (R * 1.1, -R * 1.1)), ("L", (-R * 1.1, -R * 1.1))],
                                    closed=True), FILL(hair), name="Hair Cap", clip="Head Clip"))
        head_kids[len(head_kids) - 1:len(head_kids) - 1] = [
            SHAPE(ELL(R * 0.42, R * 0.38), FILL(hair), STROKE(5), x=x * R, y=y * R)
            for x, y in ((-0.62, -0.42), (-0.28, -0.52), (0.08, -0.5), (0.44, -0.46), (0.74, -0.34))]
    if hair_style == "side_part":  # oiled side parting with a wave at the front, the classic Sri Lankan look
        cap = PATH((-R, -0.2 * R), [("C", (-0.9 * R, -0.6 * R), (-0.45 * R, -0.62 * R), (-0.3 * R, -0.66 * R)),
                                    ("C", (0.2 * R, -0.25 * R), (0.7 * R, -0.62 * R), (R, -0.3 * R)),
                                    ("L", (R * 1.1, -R * 1.1)), ("L", (-R * 1.1, -R * 1.1))], closed=True)
        head_kids.append(SHAPE(cap, FILL(hair), name="Hair Cap", clip="Head Clip"))
        head_kids.insert(len(head_kids) - 1, SHAPE(PATH((-0.3 * R, -0.66 * R), [("L", (-0.36 * R, -R))]),
                                                   STROKE(5, tuple(min(1, c * 2.2 + 0.15) for c in hair)),
                                                   clip="Head Clip"))
        head_kids.insert(len(head_kids) - 1, SHAPE(PATH(*ARC(0.25 * R, -0.95 * R, R * 0.45, 0.2, 1.2)),
                                                   STROKE(7, WHITE, 0.45), clip="Head Clip"))
    head_kids.append(NODE("Rim", SHAPE(PATH(*ARC(0, 0, R - 9, -0.75, 0.15)), STROKE(6, WHITE, 0.75))))
    head_kids.append(NODE("Shade", SHAPE(ELL(2 * R - 8, 2 * R - 8), SOFT((0.25, 0.2, 0.45), 0.16, 28, 46, -30))))
    head_kids.append(SHAPE(ELL(2 * (R - 4), 2 * (R - 4)), name="Head Clip"))  # clip only, not drawn
    if look.get("beard") and hair_style == "none":  # white hair left only above the ears
        white = cb.hex_rgb(look.get("hair_color"), (0.95, 0.95, 0.95))
        head_kids += [SHAPE(PATH((sd * R * 0.98, -R * 0.42), [("C", (sd * R * 0.7, -R * 0.36), (sd * R * 0.72, -R * 0.05),
                                                               (sd * R * 0.8, R * 0.06)),
                                                        ("L", (sd * R * 1.1, R * 0.06)), ("L", (sd * R * 1.1, -R * 0.42))],
                                 closed=True), FILL(white), STROKE(5), clip="Head Clip") for sd in (-1, 1)]
    head_fill = skin or WHITE
    head_soft = tuple(c * 0.8 for c in skin) if skin else (0.8, 0.81, 0.93)
    head_kids.append(SHAPE(ELL(2 * R, 2 * R), FILL(head_fill), SOFT(head_soft, 1.0, 42, 0, -72), STROKE(8),
                           name="Head Ball"))
    if look.get("comb"):  # konde katuwa: the half-round comb sits behind the crown; from the front only its two
        shell = (0.13, 0.1, 0.1)  # pointed ends show above the head near the top, leaning a little outward
        for sd in (-1, 1):
            tip = PATH((sd * R * 0.34, -R * 0.9), [("L", (sd * R * 0.6, -R * 1.1)),
                                                  ("C", (sd * R * 0.61, -R * 0.98), (sd * R * 0.63, -R * 0.86),
                                                   (sd * R * 0.66, -R * 0.72)),
                                                  ("L", (sd * R * 0.44, -R * 0.78))], closed=True)
            head_kids.append(SHAPE(tip, FILL(shell), STROKE(4)))
    if beauty:  # ears behind the head
        if look.get("pretty"):  # gold drop earrings hanging under the ears
            for sd in (-1, 1):
                head_kids += [SHAPE(ELL(16, 22), FILL(GOLD), STROKE(4), x=sd * R * 1.0, y=R * 0.46),
                              SHAPE(ELL(10, 10), FILL(GOLD), STROKE(3), x=sd * R * 0.99, y=R * 0.3)]
        head_kids += [SHAPE(ELL(34, 46), FILL(tuple(c * 0.93 for c in skin)), STROKE(7), x=sd * R * 0.97, y=R * 0.08)
                      for sd in (-1, 1)]
    if hair_style == "plait":  # one long plait over the shoulder, and a jasmine flower
        links = [SHAPE(ELL(40, 46), FILL(hair), STROKE(6), x=-R * 0.78 - k * 2, y=R * 0.55 + k * 38)
                 for k in range(6)]
        head_kids[0:0] = list(reversed(links))
        head_kids.insert(0, SHAPE(ELL(26, 26), FILL((1, 1, 0.97)), STROKE(4), x=R * 0.7, y=-R * 0.62))
        head_kids.append(SHAPE(RECT(R * 2.0, R * 1.2, R * 0.6), FILL(hair), STROKE(7), y=-R * 0.1))
    if hair_style == "bun":
        if look.get("pretty"):  # a string of jasmine flowers around the bun
            head_kids += [SHAPE(ELL(16, 16), FILL((1, 1, 0.96)), STROKE(3), x=math.cos(a) * R * 0.4,
                                y=-R * 1.02 + math.sin(a) * R * 0.4) for a in (PI * (0.95 + k * 0.14) for k in range(9))]
        head_kids.append(SHAPE(ELL(R * 0.76, R * 0.76), FILL(hair), STROKE(7), y=-R * 1.02))
    if hair_style == "curly":  # the curls around the head and the mullet falling behind the neck
        ring = [(math.cos(a) * R * 0.95, math.sin(a) * R * 0.95 - R * 0.08) for a in (PI * (1.08 + k * 0.12)
                                                                                         for k in range(8))]
        head_kids += [SHAPE(ELL(R * 0.56, R * 0.5), FILL(hair), STROKE(6), x=x, y=y) for x, y in ring]
        head_kids += [SHAPE(ELL(R * 0.46, R * 0.56), FILL(hair), STROKE(6), x=sd * R * 0.86, y=R * (0.1 + k * 0.34))
                      for sd in (-1, 1) for k in range(2)]  # the mullet behind the ears and the neck
    if hair_style == "long":
        head_kids.append(SHAPE(RECT(R * 2.16, R * 2.0, R * 0.7), FILL(hair), STROKE(7), y=R * 0.1))
    head = NODE("Head Pivot", NODE("Head Tilt", NODE("Head Nod", NODE("Head Bob", NODE("Head", *head_kids, y=-82.0)))),
                y=-170.0)

    # ---- torso: belt and buckle, an open jacket, cel shading that follows the scene's light
    tw = S["tw"]
    front = [SHAPE(RECT(32, 22, 6), FILL((0.95, 0.78, 0.3)), STROKE(4), y=-4.0),
             SHAPE(RECT(tw - 4, 10, 5), FILL((0.25, 0.18, 0.15)), y=-5.0)]
    if look.get("role") in ("villager_f", "teacher_saree"):  # no belt with a redda hatte or a saree
        front = []
    if jacket:
        front += [SHAPE(ELL(12, 12), FILL((0.95, 0.75, 0.25)), x=34 * S["wf"], y=by) for by in (-120.0, -75.0)]
        front.append(SHAPE(RECT(52, 165, 14), FILL(shirt), y=-83.5))
    front = front[:2] + costume + front[2:]  # belt and buckle stay on top, then the uniform, then the jacket
    front.append(SHAPE(RECT(tw - 7, 171, max(4.0, 48 * min(S["wf"], 1.2) - 3), 0.5, 1.0), name="Torso Clip", y=4.5))
    top = jacket or shirt
    cuff = GOLD if look.get("role") == "kandyan_king" else None  # a king's wide gold bracelets
    if look.get("pretty"):  # gold bangles
        cuff = GOLD
    watch = (0.2, 0.2, 0.24) if look.get("role") == "retro" else cuff  # a wristwatch on the front arm
    torso = NODE("Torso Shade",
                 SHAPE(RECT(tw, 178, 48 * min(S["wf"], 1.2), 0.5, 1.0), FILL(top),
                       SOFT((0.05, 0.02, 0.15), 0.22, 5, 34, 0), SOFT((1, 1, 0.92), 0.26, 4, -12, 0), STROKE(7)),
                 y=8.0)
    upper = NODE("Upper", head, NODE("Torso Front", *front), torso,
                 _arm("Fwd", 1, S, arm_col, watch), _arm("Back", -1, S, arm_col, cuff))
    skirt = ([_skirt(look["role"], S, pants), _skirt(look["role"], S, pants, sit=True)]
             if look.get("role") in SKIRT_ROLES else [])
    lw = 46 if look.get("role") == "retro" else 13  # wide 80s trousers
    if skirt and beauty:  # Sinhala page: a cloth for sitting on the ground after a fall, and one folded up to run
        skirt.append(_skirt_floor(look["role"], S, pants))
        if look["role"] in RUN_FOLD:
            skirt.append(_skirt(look["role"], S, pants, run=True))
        lw = 19  # legs you can see when the sarong is folded up (outlined, like the arms)
    lower = NODE("Lower", *skirt, _leg("FwdL", 1, S, leg_col, lw), _leg("BackL", -1, S, leg_col, lw))
    front_arm = NODE("Front Arm", _arm("FA", 1, S, arm_col, watch), opacity=0.0)
    body = NODE("Body", front_arm, upper, lower, y=-S["leg"])
    root = NODE("Toon", body, x=300.0, y=985.0)

    anims = _animations(S)
    sm = _state_machine()
    return ('<Rive version="1" kind="fragment"><Artboard width="600" height="1000" name="Toon Twist" id="t:art">'
            + root + sm + "".join(a.xml() for a in anims) + "</Artboard></Rive>")


# ----------------------------------------------------------------- poses
def _arm_keys(A, S, chain, side, target, shape, frame=0, hand_world=None, adjust=True):
    sx, sy = side * S["sx"], S["sy"]
    tx = target[0] + (side * 62 * (S["wf"] - 1) if adjust else 0)
    (ex, ey), (hx, hy) = ik(sx, sy, tx, target[1], ARM, ARM, -side)
    up = math.atan2(ey - sy, ex - sx)
    fw = math.atan2(hy - ey, hx - ex)
    hand = 0.0 if hand_world is None else _wrap(hand_world - fw)
    A.key(f"{chain} Upper", "rotation", up, frame).key(f"{chain} Fore", "rotation", _wrap(fw - up), frame)
    A.key(f"{chain} Hand", "rotation", hand, frame)
    if shape and frame == 0:
        A.key(f"{chain} Hand Shapes", "activeComponentId", I(f"{chain} {shape}"))


ROPE_Y, PULL_LEAN = 318.0, 0.3  # the rope's height above the ground; how far a puller leans back (radians)


def _pull_targets(S):
    """Where the two fists go when pulling: the same height above the GROUND for every build (tall or short),
    allowing for the lean back, so one straight rope can run through everybody's hands, below every chin.
    A taller person holds it lower and closer to the body (as far as the arms reach)."""
    c, sn = math.cos(PULL_LEAN), math.sin(PULL_LEAN)
    reach, out = 2 * ARM * 0.97, []
    for want, side in ((196.0, 1), (72.0, -1)):
        adj = side * 62 * (S["wf"] - 1)  # _arm_keys adds this for wide builds
        x = y = want + adj
        for _ in range(5):
            y = -((ROPE_Y - x * sn) / c - S["leg"])  # hip space: up is negative
            dy = y - S["sy"]
            x = min(want + adj, side * S["sx"] + math.sqrt(max(0.0, reach * reach - dy * dy)))
        out.append((x - adj, y))
    return out


def _gesture(S, name, fwd, back, fwd_shape="Relaxed", back_shape="Relaxed", front=False, hand_world=None,
             frames=1, loop=False):
    adjust = not front  # a hand on the face goes to the face, whatever the body's width
    """fwd/back: a target (x, y) in hip space, or a function of time (seconds) for looping gestures."""
    A = Anim("G " + name, frames, loop)
    samples = [0] if frames <= 1 else list(range(0, frames + 1, max(1, frames // 10)))
    if frames > 1 and samples[-1] != frames:
        samples.append(frames)
    for fr in samples:
        ts = fr / 60
        ft = fwd(ts) if callable(fwd) else fwd
        bt = back(ts) if callable(back) else back
        for chain in ("Fwd", "FA"):
            _arm_keys(A, S, chain, 1, ft, fwd_shape, fr, hand_world, adjust)
        _arm_keys(A, S, "Back", -1, bt, back_shape, fr)
    A.key("Front Arm", "opacity", 1.0 if front else 0.0).key("Fwd Swing", "opacity", 0.0 if front else 1.0)
    return A


def _leg_keys(A, S, chain, side, foot, frame, hip_y=0.0):
    hx = side * S["hip"]
    (kx, ky), (fx, fy) = ik(hx, hip_y, foot[0], foot[1], S["seg"], S["seg"], -1, slack=0.999)
    th = math.atan2(ky - hip_y, kx - hx)
    sh = math.atan2(fy - ky, fx - kx)
    A.key(f"{chain} Thigh", "rotation", th, frame).key(f"{chain} Shin", "rotation", _wrap(sh - th), frame)
    A.key(f"{chain} Foot", "rotation", -sh, frame)


def _animations(S):
    leg, seg, wf = S["leg"], S["seg"], S["wf"]
    anims = []

    # breathing: the chest rises and falls a little (like the classic drawing)
    A = Anim("Breathing", 157, True)
    for i in range(9):
        fr = i * 157 / 8
        b = math.sin(2.4 * fr / 60) * 3
        A.key("Head Pivot", "y", -170 + b, fr).key("Torso Shade", "scaleY", (178 - b) / 178, fr)
    anims.append(A)

    # ---- locomotion (feet are given relative to the floor; the legs are solved from the hips)
    def stand_feet(A, fr=0, spread=0.0):
        for chain, sd in (("FwdL", 1), ("BackL", -1)):
            _leg_keys(A, S, chain, sd, (sd * (S["hip"] + spread), leg - 12), fr)

    A = Anim("L Stand")
    A.key("Body", "y", -leg).key("Toon", "y", 985.0)
    for nm in ("Fwd Swing", "FA Swing", "Back Swing"):
        A.key(nm, "rotation", 0.0)
    stand_feet(A)
    anims.append(A)

    def cycle(name, speed, swing, lift, bob, arm_k, narrow):
        period = 2 * PI / speed
        frames = max(8, round(period * 60))
        A = Anim(name, frames, True)
        for i in range(13):
            fr = i * frames / 12
            ph = speed * fr / 60
            sw = math.sin(ph) * swing
            A.key("Toon", "y", 985 - abs(math.sin(ph)) * bob, fr).key("Body", "y", -leg, fr)
            lx = -narrow + sw - 26 * (wf - 1)
            rx = narrow - sw + 26 * (wf - 1)
            _leg_keys(A, S, "BackL", -1, (lx, leg - 12 - max(0, math.cos(ph)) * lift), fr)
            _leg_keys(A, S, "FwdL", 1, (rx, leg - 12 - max(0, -math.cos(ph)) * lift), fr)
            a = math.asin(max(-1, min(1, arm_k * sw / 120)))
            A.key("Fwd Swing", "rotation", -a, fr).key("FA Swing", "rotation", -a, fr).key("Back Swing", "rotation", a, fr)
        return A

    anims.append(cycle("L Walk", 8, 45, 18, 8, 0.7, 26))
    anims.append(cycle("L Run", 15, 75, 45, 18, 0.0, 20))

    A = Anim("L Sit")  # hips on the chair, thighs forward, shins down to the floor
    seat = S["seat"]
    A.key("Body", "y", -seat).key("Toon", "y", 985.0)
    for nm in ("Fwd Swing", "FA Swing", "Back Swing"):
        A.key(nm, "rotation", 0.0)
    a = math.asin(max(-0.3, min(0.5, (seat - seg - 12) / seg)))
    for chain, sd in (("FwdL", 1), ("BackL", -1)):
        hx = sd * S["hip"] * 0.5
        kx, ky = hx + seg * math.cos(a), seg * math.sin(a)
        fx, fy = kx + 12, seat - 12
        sh = math.atan2(fy - ky, fx - kx)
        A.key(f"{chain} Thigh", "rotation", a).key(f"{chain} Shin", "rotation", _wrap(sh - a))
        A.key(f"{chain} Foot", "rotation", -sh)
    anims.append(A)

    A = Anim("L Floor")  # sat down hard on the ground: hips low, legs straight out in front, toes up
    A.key("Body", "y", -FLOOR_H).key("Toon", "y", 985.0)
    for nm in ("Fwd Swing", "FA Swing", "Back Swing"):
        A.key(nm, "rotation", 0.0)
    for chain, th, toe in (("FwdL", 0.13, 0.4), ("BackL", 0.09, 0.15)):
        A.key(f"{chain} Thigh", "rotation", th).key(f"{chain} Shin", "rotation", 0.03)
        A.key(f"{chain} Foot", "rotation", -PI / 2 + toe - th - 0.03)
    anims.append(A)

    A = Anim("L Air")  # tucked legs in the air
    A.key("Body", "y", -leg).key("Toon", "y", 985.0)
    for nm in ("Fwd Swing", "FA Swing", "Back Swing"):
        A.key(nm, "rotation", 0.0)
    _leg_keys(A, S, "BackL", -1, (-40 - 26 * (wf - 1), leg - 50), 0)
    _leg_keys(A, S, "FwdL", 1, (40 + 26 * (wf - 1), leg - 50), 0)
    anims.append(A)

    # ---- gestures (hip space: hips at 0, shoulders at y=-140; +x = the way the character faces)
    rest_f, rest_b = (90, -6), (-90, -6)  # arms hang almost straight
    face_x, face_y = R * 0.12, -170 - 82 - R * 0.08
    knee = 40 + 58 * wf
    anims += [
        _gesture(S, "Rest", rest_f, rest_b),
        _gesture(S, "Explain", (135, -125), rest_b, "Open"),
        _gesture(S, "Offer", (140, -75), (-125, -70), "Open", "Open"),
        _gesture(S, "Beat", (120, -95), rest_b, "Fist"),
        _gesture(S, "Explain2", (150, -170), (-110, -65), "Open"),
        _gesture(S, "Both Up", (125, -140), (-125, -140), "Open", "Open"),
        _gesture(S, "Point", (205, -170), rest_b, "Point"),
        _gesture(S, "Shrug", (135, -170), (-135, -170), "Open", "Open"),
        (_gesture(S, "Celebrate", lambda s: (215 - math.sin(s * 10) * 20, -265 - math.sin(s * 10) * 15),
                  lambda s: (-215 + math.sin(s * 10) * 20, -265 - math.sin(s * 10) * 15), "Fist", "Fist",
                  frames=38, loop=True)
         if S.get("wide_cheer") else  # Sinhala page: a wide V, hands clear of the (bigger) head and hair
         _gesture(S, "Celebrate", lambda s: (120 - math.sin(s * 10) * 25, -300),
                  lambda s: (-120 + math.sin(s * 10) * 25, -300), "Fist", "Fist", frames=38, loop=True)),
        _gesture(S, "Facepalm", (face_x + 45, face_y), rest_b, "Flat", front=True, hand_world=PI),
        _gesture(S, "Hug", (175, -170), (90, -130), "Open", "Open"),
        _gesture(S, "Rest Seated", (knee + 18, -6), (knee - 40, -10)),
        _gesture(S, "Desk", (140, -98), (80, -98)),
        _gesture(S, "Jump Arms", (205, -245) if S.get("wide_cheer") else (120, -260),
                 (-205, -245) if S.get("wide_cheer") else (-120, -260), "Open", "Open"),
        _gesture(S, "Flail", lambda s: (140, -200 + 30 * math.sin(s * 20 + 1)),
                 lambda s: (-140, -220 + 60 * math.sin(s * 20)), "Open", "Open", frames=19, loop=True),
        _gesture(S, "Run Arms", lambda s: (60 + math.sin(s * 15) * 75, -100),
                 lambda s: (-60 - math.sin(s * 15) * 75, -100), "Fist", "Fist", frames=25, loop=True),
        _gesture(S, "Sprawl", (140, -200), (-140, -220), "Open", "Open"),
        _gesture(S, "Floor Arms", (118, 20), (-128, 20), "Open", "Open"),  # propped on both hands on the ground
        _gesture(S, "Pull Arms", *_pull_targets(S), "Fist", "Fist"),  # both fists out in front on a rope
    ]

    # ---- faces (the classic Toon Twist faces, as poses the state machine can blend between)
    def brow(A, p, side, emo):
        if emo == "shocked":
            A.key(f"{p} Brow Shapes", "activeComponentId", I(f"{p} Brow Arc"))
            A.key(f"{p} Brow", "x", side * R * 0.36).key(f"{p} Brow", "y", -R * 0.4).key(f"{p} Brow", "rotation", 0.0)
            A.key(f"{p} Brow", "scaleX", 1.0)
            return
        if emo == "angry":
            a, b = (-side * 22, -10), (side * 18, 10)
        elif emo in ("sad", "nervous", "crying"):
            a, b = (-side * 22, 8), (side * 18, -8)
        elif emo == "smug" and side == 1:
            a, b = (-20, -8), (20, -14)
        else:
            a, b = (-20, 0), (20, -2)
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        if ang > PI / 2:
            ang -= PI
        elif ang < -PI / 2:
            ang += PI
        A.key(f"{p} Brow Shapes", "activeComponentId", I(f"{p} Brow Line"))
        A.key(f"{p} Brow", "x", side * R * 0.36 + cx).key(f"{p} Brow", "y", -R * 0.4 + cy)
        A.key(f"{p} Brow", "rotation", ang).key(f"{p} Brow", "scaleX", math.dist(a, b) / 40)

    eye_of = {"happy": "Happy", "shocked": "Shocked", "crying": "Cry"}
    lid_tilt = {"neutral": lambda sd: 0, "smug": lambda sd: 3, "angry": lambda sd: 6 * sd, "sad": lambda sd: -6 * sd}
    mouth_of = {"neutral": "M Neutral", "happy": "M Happy", "sad": "M Sad", "shocked": "M Shocked",
                "angry": "M Sad", "nervous": "M Nervous", "smug": "M Smug", "crying": "M Cry"}
    tilt = {"neutral": 0.0, "happy": -0.04, "sad": 0.07, "shocked": -0.03, "angry": 0.04, "nervous": 0.02,
            "smug": -0.07, "crying": 0.08}
    for emo in EMOTIONS:
        loop = {"nervous": 72, "crying": 43}.get(emo)
        A = Anim("E " + emo, loop or 1, bool(loop))
        for p, sd in (("L", -1), ("R", 1)):
            A.key(f"{p} Eye Shapes", "activeComponentId", I(f"{p} {eye_of.get(emo, 'Open')}"))
            t_ = lid_tilt.get(emo)
            A.key(f"{p} Lid", "opacity", 1.0 if t_ else 0.0)
            tv = t_(sd) if t_ else 0
            A.key(f"{p} Lid", "rotation", math.atan2(-2 * tv, 34)).key(f"{p} Lid", "scaleX", math.hypot(34, 2 * tv) / 34)
            brow(A, p, sd, emo)
        A.key("Mouth", "activeComponentId", I(mouth_of[emo]))
        A.key("Angry Tint", "opacity", 1.0 if emo == "angry" else 0.0)
        A.key("Head Tilt", "rotation", tilt[emo])
        A.key("Tears", "opacity", 1.0 if emo == "crying" else 0.0)
        if emo == "nervous":  # the sweat drop slides down and fades, again and again
            for fr, y, op in ((0, -R * 0.15 - 6, 0.0), (10, -R * 0.15 - 4, 1.0), (55, -R * 0.15 + 12, 1.0),
                              (72, -R * 0.15 + 16, 0.0)):
                A.key("Sweat", "y", y, fr).key("Sweat", "opacity", op, fr)
        else:
            A.key("Sweat", "opacity", 0.0)
        if emo == "crying":  # drops keep falling from both eyes
            for i, (k, right) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
                phase = k * 0.5 + right * 0.25
                wrap_fr = (1 - phase) / 1.4 * 60
                y0, y1 = R * 0.85, R * 0.85 + R * 0.9
                pts = [(0, phase), (wrap_fr, 1.0), (min(43, wrap_fr + 0.5), 0.0), (43, phase)]
                for fr, ph in pts:
                    A.key(f"Drop {i}", "y", y0 + ph * (y1 - y0), fr).key(f"Drop {i}", "opacity", 0.9 * (1 - ph), fr)
        anims.append(A)

    # ---- talking: a small head bob and nod
    A = Anim("Talk Bob", 44, True)
    for fr, y, r in ((0, 0, 0), (11, -5, 0.025), (22, 0, 0), (33, -4, -0.015), (44, 0, 0)):
        A.key("Head Bob", "y", y, fr).key("Head Nod", "rotation", r, fr)
    anims.append(A)
    anims.append(Anim("Talk Rest").key("Head Bob", "y", 0.0).key("Head Nod", "rotation", 0.0))
    anims.append(Anim("Nothing"))
    for v in VISEMES:
        anims.append(Anim("V " + v).key("Mouth", "activeComponentId", I("V " + v)))
    return anims


def _state_machine():
    def layer(name, states, inp=None, durs=None, entry=0, kind="number"):
        """states: animation names; any-state transitions to state k when the input equals k."""
        trans = []
        for k, st in enumerate(states):
            if inp is None:
                continue
            if kind == "number":
                cond = f'<TransitionNumberCondition inputId="{I("in " + inp)}" opValue="equal" value="{k}"/>'
            else:
                cond = f'<TransitionBoolCondition inputId="{I("in " + inp)}" opValue="{"equal" if k else "notEqual"}"/>'
            d = (durs or {}).get(st, 200)
            trans.append(f'<StateTransition stateToId="{I("st " + name + " " + st)}" duration="{d}">{cond}'
                         f'</StateTransition>')
        body = (f'<AnyState>{"".join(trans)}</AnyState><ExitState/>'
                f'<EntryState><StateTransition stateToId="{I("st " + name + " " + states[entry])}"/></EntryState>')
        body += "".join(f'<AnimationState animationId="{I("an " + st)}" id="{I("st " + name + " " + st)}"/>'
                        for st in states)
        return f'<StateMachineLayer name="{name}" id="{I("ly " + name)}">{body}</StateMachineLayer>'

    inputs = ('<StateMachineBool name="talking" id="t:in_talking"/>'
              '<StateMachineNumber name="viseme" id="t:in_viseme"/>'
              '<StateMachineNumber name="emotion" id="t:in_emotion"/>'
              '<StateMachineNumber name="gesture" id="t:in_gesture"/>'
              '<StateMachineNumber name="loco" id="t:in_loco"/>')
    g_durs = {"G Celebrate": 150, "G Point": 160, "G Jump Arms": 110, "G Flail": 90, "G Run Arms": 90,
              "G Facepalm": 220, "G Sprawl": 250, "G Rest Seated": 300, "G Floor Arms": 140, "G Pull Arms": 140}
    viseme_layer = ('<StateMachineLayer name="Viseme" id="t:ly_viseme"><AnyState>'
                    '<StateTransition stateToId="t:st_vis_none" duration="0">'
                    '<TransitionBoolCondition inputId="t:in_talking" opValue="notEqual"/></StateTransition>'
                    + "".join(f'<StateTransition stateToId="{I("st vis " + v)}" duration="0">'
                              f'<TransitionBoolCondition inputId="t:in_talking" opValue="equal"/>'
                              f'<TransitionNumberCondition inputId="t:in_viseme" opValue="equal" value="{k}"/>'
                              f'</StateTransition>' for k, v in enumerate(VISEMES))
                    + '</AnyState><ExitState/><EntryState><StateTransition stateToId="t:st_vis_none"/></EntryState>'
                    '<AnimationState animationId="t:an_Nothing" id="t:st_vis_none"/>'
                    + "".join(f'<AnimationState animationId="{I("an V " + v)}" id="{I("st vis " + v)}"/>'
                              for v in VISEMES)
                    + '</StateMachineLayer>')
    return ('<StateMachine name="Toon" id="t:sm">' + inputs
            + layer("Breathing", ["Breathing"])
            + layer("Locomotion", ["L " + n for n in LOCO], "loco", {"L Sit": 300, "L Air": 120, "L Run": 120, "L Floor": 150})
            + layer("Gesture", ["G " + n for n in GESTURES], "gesture", g_durs)
            + layer("Emotion", ["E " + e for e in EMOTIONS], "emotion", {"E " + e: 180 for e in EMOTIONS})
            + layer("Talk", ["Talk Rest", "Talk Bob"], "talking", {"Talk Rest": 150, "Talk Bob": 150}, kind="bool")
            + viseme_layer + '</StateMachine>')


# ----------------------------------------------------------------- the driver (same arguments as draw_character)
_INST = {}
try:
    _SOURCE_HASH = hashlib.md5(Path(__file__).read_bytes()).hexdigest()
except OSError:
    _SOURCE_HASH = RIG_VERSION
LOOK_KEYS = ("build", "shirt", "pants", "jacket", "hair", "hair_color", "mustache", "glasses", "role",
             "beauty", "skin", "gender", "beard", "comb", "hat", "pretty")


def rig_path(look):
    key = hashlib.md5(json.dumps({k: look.get(k) for k in LOOK_KEYS}, sort_keys=True, default=str).encode()
                      + _SOURCE_HASH.encode())  # a new version of this file builds fresh rigs
    path = Path(tempfile.gettempdir()) / "toon_rigs" / f"v{RIG_VERSION}-{key.hexdigest()[:12]}.rml"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(rig_xml(look), encoding="utf-8")
        tmp.replace(path)
    return path


def viseme_for(mouth, t):
    """The engine's mouth openness (0-1) -> one of the 9 mouth shapes, varied like real speech."""
    k = int(t * 12)
    if mouth < 0.08:
        return 0
    if mouth < 0.25:
        return (8, 4, 5)[k % 3]
    if mouth < 0.45:
        return (2, 6, 3)[k % 3]
    if mouth < 0.7:
        return (1, 3, 2)[k % 3]
    return (7, 1)[k % 2]


def choose(look, action, at, t, talking):
    """(locomotion, gesture) for this moment."""
    if action == "fall" and look.get("beauty"):  # Sinhala page: sits down hard instead of lying like a plank
        return (5 if at > 0.2 else 0), (G["Flail"] if at < 0.34 else G["Floor Arms"])
    if action == "pull" and look.get("beauty"):  # Sinhala page: heaving on a rope
        return 0, G["Pull Arms"]
    seated = action in ("sit", "sit_desk")
    if seated:
        loco = 3
    elif action == "walk" or (action == "arrive" and at < 1.0):
        loco = 1
    elif action == "run":
        loco = 2
    elif action == "jump" and abs(math.sin(at * 4.5)) > 0.2:
        loco = 4
    else:
        loco = 0
    fixed = {"point": "Point", "shrug": "Shrug", "celebrate": "Celebrate", "facepalm": "Facepalm", "hug": "Hug",
             "jump": "Jump Arms", "run": "Run Arms"}.get(action)
    if action == "fall":
        fixed = "Flail" if at < 0.45 else "Sprawl"
    if fixed:
        return loco, G[fixed]
    base = G["Desk"] if action == "sit_desk" else G["Rest Seated"] if seated else G["Rest"]
    if talking and action in ("idle", "sit", "sit_desk", "arrive", "tremble", "dizzy") and loco != 1:
        order = getattr(cb, "TALK_ORDER", ["explain", "offer", "beat", "explain2", "rest", "both_up"])
        seed = (sum(map(ord, str(look.get("shirt", "")) + str(look.get("hat", "")))) % 97) * 0.37
        name = order[(int((t + seed) / 0.85) * 5 + int(seed)) % len(order)]
        return loco, TALK_MAP.get(name, base)
    return loco, base


def draw(ctx, look, x, feet, s, face, emo, mouth, talking, blink, t, hop=0.0, action="idle", at=0.0, loom=1.0,
         prop=None):
    ctx.save()
    try:
        _draw(ctx, look, x, feet, s, face, emo, mouth, talking, blink, t, hop, action, at, loom, prop)
    finally:
        ctx.restore()


_ROPE = {}  # the fists of everybody who is pulling in this frame (screen points, one entry a person): overlay()


def overlay(ctx, to=None):
    """Drawn once over the whole cast: one taut rope through the fists of everyone who is pulling, with a loose
    end behind the last puller. to = a screen point where the rope ends (a well painted in the set): the rope
    runs there and gets thinner with the distance; without it the rope leaves the picture the way they face.
    Nothing when nobody pulls."""
    if not _ROPE:
        return
    ropes = list(_ROPE.values())
    _ROPE.clear()
    f, s = ropes[0]["f"], ropes[0]["s"]
    hands = sorted((h for r in ropes for h in r["hands"]), key=lambda h: f * h[0])
    ctx.save()
    ctx.identity_matrix()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    lead, tail = hands[-1], hands[0]
    if to is not None and f * (to[0] - lead[0]) < 40 * s:
        to = None  # the spot is behind them or right at their hands: the rope just leaves the picture
    far = [to] if to is not None else [(lead[0] + f * 90 * s, lead[1] - 6 * s), (lead[0] + f * 6000, lead[1] - 6 * s)]
    line = hands + far
    for width, col in ((20 * s, INK), (11.5 * s, (0.84, 0.69, 0.42))):
        ctx.set_line_width(width)
        ctx.set_source_rgb(*col)
        ctx.move_to(tail[0] - f * 30 * s, tail[1] + 78 * s)  # the loose end hangs down behind the last fist
        ctx.curve_to(tail[0] - f * 62 * s, tail[1] + 50 * s, tail[0] - f * 44 * s, tail[1] + 4 * s, *tail)
        for q in hands[1:]:
            ctx.line_to(*q)
        if to is None:
            for q in far:
                ctx.line_to(*q)
            ctx.stroke()
        else:  # to a spot farther away: the same rope in short pieces, each a little thinner
            ctx.stroke()
            n = 14
            for i in range(n):
                k0, k1 = i / n, (i + 1) / n
                ctx.set_line_width(width * (1 - 0.5 * (k0 + k1) / 2))
                ctx.move_to(lead[0] + (to[0] - lead[0]) * k0, lead[1] + (to[1] - lead[1]) * k0)
                ctx.line_to(lead[0] + (to[0] - lead[0]) * k1, lead[1] + (to[1] - lead[1]) * k1)
                ctx.stroke()
    ctx.set_source_rgba(0.42, 0.29, 0.14, 0.9)  # the twist of the strands: short slanted marks along the rope
    for (x0, y0), (x1, y1) in zip(line, line[1:]):
        n = math.hypot(x1 - x0, y1 - y0)
        if n < 1:
            continue
        ux, uy = (x1 - x0) / n, (y1 - y0) / n
        thin = to is not None and (x1, y1) == tuple(to)
        d = 9 * s
        while d < min(n, 3000):
            k = s * (1 - 0.5 * d / n) if thin else s
            cx_, cy_ = x0 + ux * d, y0 + uy * d
            ctx.set_line_width(2.6 * k)
            ctx.move_to(cx_ - (ux * 4 - uy * 4.6) * k, cy_ - (uy * 4 + ux * 4.6) * k)
            ctx.line_to(cx_ + (ux * 4 - uy * 4.6) * k, cy_ + (uy * 4 + ux * 4.6) * k)
            ctx.stroke()
            d += 17 * k
    for hx_, hy_ in hands:  # every fist closed over the rope: palm, three knuckles on top
        ctx.set_source_rgb(*(INK if HAND_STYLE == "black" else (1, 1, 1)))
        ctx.arc(hx_, hy_, 17 * s, 0, 2 * PI)
        ctx.fill()
        for d_ in (-13, 0, 13):
            ctx.arc(hx_ + d_ * s, hy_ - 13 * s, 7 * s, 0, 2 * PI)
            ctx.fill()
        if HAND_STYLE != "black":
            ctx.set_source_rgb(*INK)
            ctx.set_line_width(4 * s)
            ctx.arc(hx_, hy_, 17 * s, 0, 2 * PI)
            ctx.stroke()
        else:
            ctx.set_source_rgba(1, 1, 1, 0.3)
            ctx.set_line_width(1.6 * s)
            for d_ in (-6.5, 6.5):
                ctx.move_to(hx_ + d_ * s, hy_ - 19 * s)
                ctx.line_to(hx_ + d_ * s, hy_ - 7 * s)
                ctx.stroke()
    ctx.restore()


def _draw(ctx, look, x, feet, s, face, emo, mouth, talking, blink, t, hop, action, at, loom, prop):
    from rml_character import RMLCharacter
    key = (id(look), s > 2)  # the huge blurred shoulder in over-the-shoulder shots has its own copy
    inst = _INST.get(key)
    if inst is None or inst["look"] is not look or t < inst["t"] - 0.05 or t - inst["t"] > 1.5:
        inst = {"ch": RMLCharacter(str(rig_path(look))), "t": t, "warm": True, "look": look}
        _INST[key] = inst
    ch = inst["ch"]
    f = 1 if (face or 1) > 0 else -1
    S = spec(look)
    seated = action in ("sit", "sit_desk")
    loco, gesture = choose(look, action, at, t, talking)
    holding = prop in cb.PROPS and gesture != G["Facepalm"]
    on_head = bool(look.get("beauty")) and prop in getattr(cb, "HEAD_LOADS", ())  # Sinhala page: a made thing
    if on_head:                                                                    # balanced on the head, hands free
        holding = False
    ch.set("emotion", EMOTIONS.index(emo) if emo in EMOTIONS else 0)
    ch.set("talking", bool(talking))
    ch.set("viseme", viseme_for(mouth, t) if talking else 0)
    ch.set("gesture", gesture)
    ch.set("loco", loco)
    L = cb._LIGHT.get("dir", -1) or -1
    ov = {(I("Face"), "x"): R * 0.13 if face else 0.0, (I("Rim"), "scaleX"): float(L * f),
          (I("Shade"), "scaleX"): float(L * f), (I("Torso Shade"), "scaleX"): float(L * f)}
    if blink:
        for p in ("L", "R"):
            ov[(I(f"{p} Eye Shapes"), "activeComponentId")] = I(f"{p} Closed")
            ov[(I(f"{p} Lid"), "opacity")] = 0.0
    floor = loco == 5
    if look.get("role") in SKIRT_ROLES:  # sarong / saree: hanging straight, or over the lap when seated
        folded = loco == 2 and I("Skirt Run") in ch.objs  # running: the sarong folded up above the knees
        on_floor = floor and I("Skirt Floor") in ch.objs
        ov[(I("Skirt"), "opacity")] = 0.0 if (seated or folded or on_floor) else 1.0
        ov[(I("Skirt Sit"), "opacity")] = 1.0 if seated else 0.0
        if I("Skirt Run") in ch.objs:
            ov[(I("Skirt Run"), "opacity")] = 1.0 if folded else 0.0
        if I("Skirt Floor") in ch.objs:
            ov[(I("Skirt Floor"), "opacity")] = 1.0 if on_floor else 0.0
    if floor:  # sitting on the ground: the body leans back on the hands, the legs stay flat
        ov[(I("Upper"), "rotation")] = -0.16
    if holding:
        for chain in ("Fwd", "FA"):
            ov[(I(f"{chain} Hand Shapes"), "activeComponentId")] = I(f"{chain} Fist")
    ch.overrides = ov
    if inst.pop("warm", False):  # first frame: settle into the pose instead of blending in from rest
        for _ in range(15):
            ch.advance(1 / 30)
    else:
        ch.advance(max(0.0, min(0.1, t - inst["t"])))
    inst["t"] = t

    p = cb.pose(action, at, t, talking, face, 0.0)
    lift = hop + (0.0 if action in ("fall", "walk", "run", "arrive") else p["dy"])
    sat = action == "fall" and bool(look.get("beauty"))  # Sinhala page: a hop of surprise, then down on the bottom
    pulling = action == "pull" and bool(look.get("beauty"))  # Sinhala page: leaning back, heaving on a rope
    if pulling:
        heave = math.sin(at * 8.5)
        p = dict(p, extras=[], rot=-f * (PULL_LEAN + 0.07 * heave), dx=-f * 11 * heave)
    if sat:
        land = max(0.0, at - 0.3)
        p = dict(p, extras=[], dx=0.0,
                 rot=-f * (0.5 * math.sin(min(1.0, at / 0.3) * PI / 2) if at < 0.3
                           else 0.5 * math.exp(-land * 7) * math.cos(land * 13)))  # rocks back, then legs lie flat
        lift = (55 * math.sin(PI * min(1.0, at / 0.24)) if at < 0.24
                else 16 * abs(math.sin(land * 11)) * math.exp(-land * 5))
    ctx.translate(x, feet)
    ctx.scale(s, s * loom)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)

    # ground shadow (shrinks in the air, stretches when lying down), dust after a fall
    lying = action == "fall" and at > 0.3 and not sat
    sw = 120 * max(0.45, 1 - lift / 300) * (2.6 if lying else 1.7 if sat and at > 0.25 else 1)
    g = cairo.RadialGradient(0, 0, 5, 0, 0, sw)
    sh = cb._LIGHT.get("shadow", (0.1, 0.1, 0.25))
    g.add_color_stop_rgba(0, *sh, 0.5)
    g.add_color_stop_rgba(1, *sh, 0)
    ctx.save()
    ctx.translate((f * 300 if lying else f * 70 if sat and at > 0.25 else 0) - L * 40, 0)
    ctx.scale(1, 0.28)
    ctx.arc(0, 0, sw, 0, 2 * PI)
    ctx.set_source(g)
    ctx.fill()
    ctx.restore()
    if "dust" in p["extras"]:
        k = (at - 0.3) / 0.7
        for j in range(6):
            ctx.arc(f * (180 + j * 90), -15 - j % 2 * 20 - k * 30, 20 + k * 60 + j * 6, 0, 2 * PI)
            ctx.set_source_rgba(0.85, 0.78, 0.65, 0.7 * (1 - k))
            ctx.fill()

    if sat and 0.28 < at < 1.1:  # a puff of dust on both sides where the bottom lands
        k = (at - 0.28) / 0.82
        for j in range(6):
            sd = -1 if j % 2 else 1
            ctx.arc(sd * (70 + j * 22 + k * 110), -12 - (j % 3) * 14 - k * 34, 16 + k * 44 + j * 4, 0, 2 * PI)
            ctx.set_source_rgba(0.87, 0.8, 0.68, 0.75 * (1 - k))
            ctx.fill()
    if action == "run" and look.get("beauty"):  # little clouds of dust kicked up behind the feet
        for j in range(4):
            age = (at * 3.2 + j / 4) % 1
            ctx.arc(-f * (70 + age * 190), -10 - age * 34, 13 + age * 36, 0, 2 * PI)
            ctx.set_source_rgba(0.87, 0.8, 0.68, 0.6 * (1 - age))
            ctx.fill()
    ctx.translate(p["dx"], -lift)
    sq = 1.0  # squash & stretch: stretch while flying, squash on landing
    if sat:  # a soft squash as the bottom hits the ground
        sq = 1 - 0.13 * math.exp(-((at - 0.33) / 0.07) ** 2)
    if action in ("jump", "celebrate"):
        speed = 4.5 if action == "jump" else 6
        h = abs(math.sin(at * speed))
        sq = 1 - 0.14 * (1 - h / 0.15) if h < 0.15 else 1 + 0.09 * abs(math.cos(at * speed))
    elif hop > 0 and not sat:
        sq = 1 + min(0.12, hop / 400)
    ctx.scale(1 / math.sqrt(sq), sq)
    if "speed" in p["extras"]:
        for j in range(6):
            y0 = -90 - j * 85
            x0 = -f * (110 + (j % 2) * 50)
            cb.line(ctx, [(x0, y0), (x0 - f * (170 + j * 25), y0)], 7, (1, 1, 1))
    ctx.rotate(p["rot"])
    if seated:
        cb.draw_chair(ctx, f, -S["seat"] + 12, S["wf"])

    ch.draw(ctx, 0.0, 0.0, 1.0, f)

    def P(name, lx=0.0, ly=0.0):
        ax, ay = ch.world_point(I(name), lx, ly)
        return f * (ax - 300), ay - 985

    if pulling:  # the fists go on ONE rope shared by everybody pulling: overlay() draws it over the whole cast
        _ROPE[id(look)] = {"f": f, "s": math.hypot(*ctx.user_to_device_distance(1.0, 0.0)),
                           "hands": [ctx.user_to_device(*P("Back Hand", 2.0)),
                                     ctx.user_to_device(*P("Fwd Hand", 2.0))]}
    if holding and not pulling:  # the prop in the forward hand, fingers wrapped over the grip
        hnd, elbow = P("Fwd Hand", 2.0), P("Fwd Fore")
        if look.get("beauty"):  # Sinhala page: a made thing lies beside someone who has sat down hard
            cb.HOLDER_ON_FLOOR = floor
        cb.draw_prop(ctx, prop, hnd, elbow, f, t)
        if HAND_STYLE == "black":  # a black hand closed around the grip: palm, three knuckles, the thumb
            ctx.save()
            ctx.translate(*hnd)
            ctx.rotate(math.atan2(hnd[1] - elbow[1], hnd[0] - elbow[0]))
            ctx.set_source_rgb(*INK)
            ctx.arc(0, 0, 16, 0, 2 * PI)
            ctx.fill()
            for d in (-36, 0, 36):
                ctx.arc(15.5 * math.cos(math.radians(d)), 15.5 * math.sin(math.radians(d)), 6.8, 0, 2 * PI)
                ctx.fill()
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            ctx.set_line_width(8.5)
            ctx.move_to(-7, -13 * f)
            ctx.line_to(9, -17 * f)
            ctx.stroke()
            ctx.set_source_rgba(1, 1, 1, 0.3)  # thin creases between the fingers
            ctx.set_line_width(1.6)
            for d in (-18, 18):
                c, sn = math.cos(math.radians(d)), math.sin(math.radians(d))
                ctx.move_to(9 * c, 9 * sn)
                ctx.line_to(20 * c, 20 * sn)
                ctx.stroke()
            ctx.restore()
        else:
            ctx.arc(hnd[0], hnd[1], 15, 0, 2 * PI)
            cb.fill_stroke(ctx, (1, 1, 1), 5)
    hx, hy = P("Head")
    m = ch.objs[I("Head")].world
    ang = math.atan2(m.yx, m.xx) * f
    ctx.save()
    ctx.translate(hx, hy)
    ctx.rotate(ang)
    ctx.translate(0, -min(28, lift * 0.12))  # follow-through: the hat lags behind the head
    if look.get("hat", "none") != "none":
        cb.draw_hat(ctx, look, 0.0, R, face)
    if on_head and not floor:  # the load sits on the crown and follows every nod
        cb.draw_head_load(ctx, prop, R, f, False)
    ctx.restore()
    if on_head and floor:  # sat down hard: the load lies on the ground beside him
        cb.draw_head_load(ctx, prop, R, f, True)
    if sat and at > 0.42:  # seeing stars: three of them circle over the head
        k = min(1.0, (at - 0.42) / 0.25)
        for j in range(3):
            a_ = at * 4.2 + j * 2 * PI / 3
            cb.star(ctx, hx + math.cos(a_) * 96, hy - R - 34 + math.sin(a_) * 20, (15 + 5 * math.sin(a_)) * k)
    if ch.objs[I("Front Arm")].opacity > 0.01:  # a hand on the face goes over the hat brim too
        front = inst.get("front_shapes")
        if front is None:
            front = set()
            stack = [ch.objs[I("Front Arm")]]
            while stack:
                o = stack.pop()
                front.add(o)
                stack.extend(o.children)
            inst["front_shapes"] = front
        every = ch.shapes
        ch.shapes = [o for o in every if o in front]
        try:
            ch.draw(ctx, 0.0, 0.0, 1.0, f)
        finally:
            ch.shapes = every
    if action == "sit_desk":  # the desk hides the lap, like in a sitcom
        cb.draw_desk(ctx, f, -S["seat"] - 85)
    if "stars" in p["extras"]:
        for j in range(3):
            a = t * 4 + j * 2 * PI / 3
            cb.star(ctx, hx + 90 * math.cos(a), hy - R - 25 + 22 * math.sin(a), 18)
    if "shake" in p["extras"]:
        for side in (-1, 1):
            for j in range(2):
                ctx.arc(hx + side * (R + 18 + j * 16), hy, 26 + j * 14, -0.6 if side > 0 else PI - 0.6,
                        0.6 if side > 0 else PI + 0.6)
                ctx.set_source_rgb(*INK)
                ctx.set_line_width(5)
                ctx.stroke()


def install(module):
    global cb
    cb = module
