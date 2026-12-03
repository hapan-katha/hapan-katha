"""Draws a character written in Rive's text format (RML) with Cairo, without the Rive runtime.

Supports what our family characters use: Nodes, Shapes (Rectangle, Ellipse, PointsPath), Solo groups, bones
(RootBone / Bone), fills and strokes with solid colours, inner feathers (soft shading), clipping shapes,
linear animations (hold / linear / cubic keys) and a state machine (bool, number and trigger inputs,
Any-state and state transitions with blend durations and exit times).

    ch = RMLCharacter("characters/sam.rml")
    ch.set("emotion", 1); ch.set("talking", True); ch.fire("wave")
    ch.advance(1 / 30)
    ch.draw(ctx, x=540, feet=1800, scale=1.6, facing=1)
"""
import math
import xml.etree.ElementTree as ET

import cairo

TRANSFORMABLE = {"Node", "Shape", "Solo", "RootBone", "Bone"}
GEOMETRY = {"Rectangle", "Ellipse", "PointsPath"}
DEFAULTS = {"x": 0.0, "y": 0.0, "rotation": 0.0, "scaleX": 1.0, "scaleY": 1.0, "opacity": 1.0, "length": 0.0}


def _num(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _color(el):
    sc = el.find("SolidColor")
    v = (sc.get("colorValue") if sc is not None else None) or "FF000000"
    v = int(v, 16)
    return ((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255, ((v >> 24) & 255) / 255


class Obj:
    __slots__ = ("id", "tag", "name", "parent", "children", "props", "setup", "geoms", "paints", "clips",
                 "world", "opacity", "visible")

    def __init__(self, el, parent, oid):
        self.id, self.tag, self.name, self.parent = oid, el.tag, el.get("name", ""), parent
        self.children, self.geoms, self.paints, self.clips = [], [], [], []
        self.props = dict(DEFAULTS)
        for k in ("x", "y", "rotation", "scaleX", "scaleY", "opacity", "length"):
            if el.get(k) is not None:
                self.props[k] = _num(el.get(k))
        if el.get("activeComponentId"):
            self.props["activeComponentId"] = el.get("activeComponentId")
        self.setup = dict(self.props)
        self.world, self.opacity, self.visible = cairo.Matrix(), 1.0, True


# ----------------------------------------------------------------- geometry
def _rect_path(ctx, g):
    w, h = _num(g.get("width")), _num(g.get("height"))
    ox, oy = _num(g.get("originX"), 0.5), _num(g.get("originY"), 0.5)
    x0, y0 = -w * ox, -h * oy
    tl = _num(g.get("cornerRadiusTL"))
    if g.get("linkCornerRadius") == "false":
        rs = [_num(g.get(k)) for k in ("cornerRadiusTL", "cornerRadiusTR", "cornerRadiusBR", "cornerRadiusBL")]
    else:
        rs = [tl] * 4
    m = min(w, h) / 2
    rs = [max(0.0, min(r, m)) for r in rs]
    ctx.new_sub_path()
    ctx.move_to(x0 + rs[0], y0)
    ctx.line_to(x0 + w - rs[1], y0)
    if rs[1]:
        ctx.arc(x0 + w - rs[1], y0 + rs[1], rs[1], -math.pi / 2, 0)
    ctx.line_to(x0 + w, y0 + h - rs[2])
    if rs[2]:
        ctx.arc(x0 + w - rs[2], y0 + h - rs[2], rs[2], 0, math.pi / 2)
    ctx.line_to(x0 + rs[3], y0 + h)
    if rs[3]:
        ctx.arc(x0 + rs[3], y0 + h - rs[3], rs[3], math.pi / 2, math.pi)
    ctx.line_to(x0, y0 + rs[0])
    if rs[0]:
        ctx.arc(x0 + rs[0], y0 + rs[0], rs[0], math.pi, 1.5 * math.pi)
    ctx.close_path()


def _ellipse_path(ctx, g):
    w, h = _num(g.get("width")), _num(g.get("height"))
    ox, oy = _num(g.get("originX"), 0.5), _num(g.get("originY"), 0.5)
    if w <= 0 or h <= 0:
        return
    ctx.save()
    ctx.translate(-w * ox + w / 2, -h * oy + h / 2)
    ctx.scale(w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(0, 0, 1, 0, 2 * math.pi)
    ctx.restore()
    ctx.close_path()


def _points_path(ctx, g):
    verts = []
    for v in g:
        x, y = _num(v.get("x")), _num(v.get("y"))
        if v.tag == "CubicMirroredVertex":
            r, d = _num(v.get("rotation")), _num(v.get("distance"))
            c, s = math.cos(r) * d, math.sin(r) * d
            verts.append({"p": (x, y), "in": (x - c, y - s), "out": (x + c, y + s), "r": 0.0})
        elif v.tag == "CubicAsymmetricVertex":
            r, di, do = _num(v.get("rotation")), _num(v.get("inDistance")), _num(v.get("outDistance"))
            c, s = math.cos(r), math.sin(r)
            verts.append({"p": (x, y), "in": (x - c * di, y - s * di), "out": (x + c * do, y + s * do), "r": 0.0})
        elif v.tag == "CubicDetachedVertex":
            ri, rd = _num(v.get("inRotation")), _num(v.get("outRotation"))
            di, do = _num(v.get("inDistance")), _num(v.get("outDistance"))
            verts.append({"p": (x, y), "in": (x + math.cos(ri) * di, y + math.sin(ri) * di),
                          "out": (x + math.cos(rd) * do, y + math.sin(rd) * do), "r": 0.0})
        else:
            verts.append({"p": (x, y), "in": None, "out": None, "r": _num(v.get("radius"))})
    if not verts:
        return
    closed = g.get("isClosed", "true") != "false"
    n = len(verts)

    def corner(i):
        """For a straight vertex with a radius: the points where the rounding starts and ends."""
        v = verts[i]
        if v["in"] is not None or v["r"] <= 0 or (not closed and i in (0, n - 1)):
            return None
        p, a, b = v["p"], verts[(i - 1) % n]["p"], verts[(i + 1) % n]["p"]
        la, lb = math.dist(p, a) or 1, math.dist(p, b) or 1
        r = min(v["r"], la / 2, lb / 2)
        return ((p[0] + (a[0] - p[0]) / la * r, p[1] + (a[1] - p[1]) / la * r),
                (p[0] + (b[0] - p[0]) / lb * r, p[1] + (b[1] - p[1]) / lb * r))

    ctx.new_sub_path()
    c0 = corner(0)
    start = c0[1] if c0 else verts[0]["p"]
    ctx.move_to(*start)
    segs = range(1, n + 1) if closed else range(1, n)
    for k in segs:
        i, j = (k - 1) % n, k % n
        a, b = verts[i], verts[j]
        cb_ = corner(j)
        end = cb_[0] if cb_ else b["p"]
        if a["out"] is not None or b["in"] is not None:
            c1 = a["out"] if a["out"] is not None else a["p"]
            c2 = b["in"] if b["in"] is not None else b["p"]
            ctx.curve_to(c1[0], c1[1], c2[0], c2[1], end[0], end[1])
        else:
            ctx.line_to(*end)
        if cb_ and (closed or j != 0):
            p = b["p"]
            k1 = (cb_[0][0] + (p[0] - cb_[0][0]) * 0.552, cb_[0][1] + (p[1] - cb_[0][1]) * 0.552)
            k2 = (cb_[1][0] + (p[0] - cb_[1][0]) * 0.552, cb_[1][1] + (p[1] - cb_[1][1]) * 0.552)
            ctx.curve_to(k1[0], k1[1], k2[0], k2[1], cb_[1][0], cb_[1][1])
    if closed:
        ctx.close_path()


def _build_path(ctx, geoms):
    ctx.new_path()
    for g in geoms:
        if g.tag == "Rectangle":
            _rect_path(ctx, g)
        elif g.tag == "Ellipse":
            _ellipse_path(ctx, g)
        elif g.tag == "PointsPath":
            _points_path(ctx, g)


# ----------------------------------------------------------------- animation
def _bezier_ease(x1, y1, x2, y2, x):
    """Cubic-bezier easing (like CSS): progress x in 0..1 -> eased value."""
    lo, hi = 0.0, 1.0
    for _ in range(24):
        t = (lo + hi) / 2
        bx = 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3
        if bx < x:
            lo = t
        else:
            hi = t
    t = (lo + hi) / 2
    return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3


class Anim:
    def __init__(self, el):
        self.name = el.get("name", "")
        self.fps = _num(el.get("fps"), 60.0) or 60.0
        self.frames = max(1.0, _num(el.get("duration"), 60.0))
        self.loop = el.get("loopValue", "oneShot")
        self.keys = []  # (object id, property, [(frame, value, interp, ease)])
        for ko in el.iter("KeyedObject"):
            for kp in ko.iter("KeyedProperty"):
                ks = []
                for kf in kp:
                    if kf.tag not in ("KeyFrameDouble", "KeyFrameId"):
                        continue
                    ce = kf.find("CubicEaseInterpolator")
                    ease = tuple(_num(ce.get(k)) for k in ("x1", "y1", "x2", "y2")) if ce is not None else None
                    val = kf.get("value") if kf.tag == "KeyFrameId" else _num(kf.get("value"))
                    ks.append((_num(kf.get("frame")), val, kf.get("interpolationType") or "linear", ease))
                ks.sort(key=lambda k: k[0])
                if ks:
                    self.keys.append((ko.get("objectId"), kp.get("property"), ks))

    @property
    def seconds(self):
        return self.frames / self.fps

    def local_time(self, t):
        if self.loop == "loop":
            return t % self.seconds
        if self.loop == "pingPong":
            k = t % (2 * self.seconds)
            return k if k <= self.seconds else 2 * self.seconds - k
        return min(t, self.seconds)

    @staticmethod
    def sample(ks, frame):
        if frame <= ks[0][0] or len(ks) == 1:
            return ks[0][1]
        if frame >= ks[-1][0]:
            return ks[-1][1]
        for a, b in zip(ks, ks[1:]):
            if a[0] <= frame <= b[0]:
                if isinstance(a[1], str) or a[2] == "hold":
                    return a[1]
                u = (frame - a[0]) / ((b[0] - a[0]) or 1)
                if a[2] == "cubic" and a[3]:
                    u = _bezier_ease(*a[3], u)
                return a[1] + (b[1] - a[1]) * u
        return ks[-1][1]

    def apply(self, objs, t, mix):
        frame = self.local_time(t) * self.fps
        for oid, prop, ks in self.keys:
            o = objs.get(oid)
            if o is None:
                continue
            v = self.sample(ks, frame)
            if isinstance(v, str):
                if mix >= 0.5:
                    o.props[prop] = v
            else:
                cur = o.props.get(prop, DEFAULTS.get(prop, 0.0))
                o.props[prop] = v if mix >= 1 else cur + (v - cur) * mix


# ----------------------------------------------------------------- state machine
class Layer:
    def __init__(self, el):
        self.name = el.get("name", "")
        self.states, self.trans, self.any, self.entry = {}, {}, [], None
        for st in el:
            ts = [self._transition(t) for t in st if t.tag == "StateTransition"]
            if st.tag == "AnyState":
                self.any = ts
            elif st.tag == "EntryState":
                self.entry = ts[0]["to"] if ts else None
            elif st.tag == "AnimationState":
                self.states[st.get("id")] = st.get("animationId")
                self.trans[st.get("id")] = ts
        self.cur, self.time, self.prev, self.prev_time, self.mix, self.mix_dur = self.entry, 0.0, None, 0.0, 1.0, 0.0

    @staticmethod
    def _transition(t):
        conds = []
        for c in t:
            if c.tag == "TransitionBoolCondition":
                conds.append(("bool", c.get("inputId"), c.get("opValue", "equal")))
            elif c.tag == "TransitionNumberCondition":
                conds.append(("number", c.get("inputId"), c.get("opValue", "equal"), _num(c.get("value"))))
            elif c.tag == "TransitionTriggerCondition":
                conds.append(("trigger", c.get("inputId")))
        exit_ = None
        if t.get("enableExitTime") == "true":
            exit_ = (_num(t.get("exitTime")), t.get("exitTimeIsPercetange", t.get("exitTimeIsPercentage")) == "true")
        return {"to": t.get("stateToId"), "dur": _num(t.get("duration")) / 1000.0, "conds": conds, "exit": exit_}


class RMLCharacter:
    def __init__(self, path):
        root = ET.parse(path).getroot()
        ab = root.find("Artboard") if root.tag != "Artboard" else root
        self.width, self.height = _num(ab.get("width"), 600), _num(ab.get("height"), 1000)
        self.objs, self.shapes, self.top, self._auto = {}, [], [], 0
        for el in ab:
            if el.tag in TRANSFORMABLE:
                self.top.append(self._build(el, None, []))
        self.anims = {a.get("id"): Anim(a) for a in ab.iter("LinearAnimation")}
        self.inputs, self.input_ids, self.input_kind, self.triggers = {}, {}, {}, set()
        self.layers = []
        sm = ab.find("StateMachine")
        if sm is not None:
            for el in sm:
                kind = {"StateMachineBool": "bool", "StateMachineNumber": "number",
                        "StateMachineTrigger": "trigger"}.get(el.tag)
                if kind:
                    self.input_ids[el.get("name")] = el.get("id")
                    self.input_kind[el.get("id")] = kind
                    self.inputs[el.get("id")] = False if kind == "bool" else 0.0
                elif el.tag == "StateMachineLayer":
                    self.layers.append(Layer(el))
        self.clock = 0.0
        self.overrides = {}  # (object id, property) -> value, applied after the animations (e.g. holding a prop)
        self._apply()

    # --- building
    def _build(self, el, parent, inherited_clips):
        oid = el.get("id")
        if not oid:
            self._auto += 1
            oid = f"auto:{self._auto}"
        o = Obj(el, parent, oid)
        self.objs[oid] = o
        own_clips = [c.get("sourceId") for c in el if c.tag == "ClippingShape"]
        o.clips = inherited_clips + own_clips
        if el.tag == "Shape":
            self.shapes.append(o)
        for c in el:
            if c.tag in GEOMETRY:
                o.geoms.append(c)
            elif c.tag in ("Fill", "Stroke"):
                fe = c.find("Feather")
                feather = None
                if fe is not None:
                    feather = (fe.get("inner") == "true", _num(fe.get("strength")), _num(fe.get("offsetX")),
                               _num(fe.get("offsetY")))
                o.paints.append({"kind": c.tag, "color": _color(c), "rule": c.get("fillRule", "nonZero"),
                                 "width": _num(c.get("thickness"), 1.0), "cap": c.get("cap", "butt"),
                                 "join": c.get("join", "miter"), "feather": feather})
            elif c.tag in TRANSFORMABLE:
                o.children.append(self._build(c, o, o.clips if el.tag != "Shape" else inherited_clips))
        return o

    # --- inputs
    def set(self, name, value):
        iid = self.input_ids.get(name)
        if iid is None:
            return False
        self.inputs[iid] = bool(value) if self.input_kind[iid] == "bool" else float(value)
        return True

    def fire(self, name):
        iid = self.input_ids.get(name)
        if iid is not None:
            self.triggers.add(iid)

    def _ok(self, cond):
        kind, iid = cond[0], cond[1]
        if kind == "trigger":
            return iid in self.triggers
        v = self.inputs.get(iid)
        if kind == "bool":
            return bool(v) == (cond[2] != "notEqual")
        op, target = cond[2], cond[3]
        return {"equal": v == target, "notEqual": v != target, "lessThan": v < target,
                "lessThanOrEqual": v <= target, "greaterThan": v > target,
                "greaterThanOrEqual": v >= target}.get(op, v == target)

    def _can(self, layer, tr, from_any):
        if from_any and tr["to"] == layer.cur:
            return False
        if tr["exit"] and not from_any:
            a = self.anims.get(layer.states.get(layer.cur))
            need = tr["exit"][0] / 100 * (a.seconds if a else 0) if tr["exit"][1] else tr["exit"][0] / 1000
            if layer.time < need:
                return False
        return all(self._ok(c) for c in tr["conds"])

    # --- time
    def advance(self, dt):
        for L in self.layers:
            for _ in range(3):  # allow a couple of chained transitions in one frame
                tr = next((t for t in L.any if self._can(L, t, True)), None)
                if tr is None:
                    tr = next((t for t in L.trans.get(L.cur, []) if self._can(L, t, False)), None)
                if tr is None:
                    break
                L.prev, L.prev_time = L.cur, L.time
                L.cur, L.time = tr["to"], 0.0
                L.mix, L.mix_dur = (0.0, tr["dur"]) if tr["dur"] > 0 else (1.0, 0.0)
            L.time += dt
            L.prev_time += dt
            if L.mix < 1:
                L.mix = min(1.0, L.mix + dt / L.mix_dur) if L.mix_dur > 0 else 1.0
        self.triggers.clear()
        self.clock += dt
        self._apply()

    def _apply(self):
        for L in self.layers:
            if L.prev is not None and L.mix < 1:
                a = self.anims.get(L.states.get(L.prev))
                if a:
                    a.apply(self.objs, L.prev_time, 1.0)
            a = self.anims.get(L.states.get(L.cur))
            if a:
                a.apply(self.objs, L.time, L.mix if L.prev is not None else 1.0)
        for (oid, prop), v in self.overrides.items():
            if oid in self.objs:
                self.objs[oid].props[prop] = v
        for o in self.top:
            self._world(o, cairo.Matrix(), 1.0, True)

    def _world(self, o, parent_m, parent_op, visible):
        p = o.props
        if o.tag == "Bone" and o.parent is not None and o.parent.tag in ("Bone", "RootBone"):
            tx, ty = o.parent.props["length"], 0.0
        else:
            tx, ty = p["x"], p["y"]
        c, s = math.cos(p["rotation"]), math.sin(p["rotation"])
        local = cairo.Matrix(c * p["scaleX"], s * p["scaleX"], -s * p["scaleY"], c * p["scaleY"], tx, ty)
        o.world = local.multiply(parent_m)
        o.opacity = parent_op * max(0.0, min(1.0, p["opacity"]))
        o.visible = visible and o.opacity > 0.002
        active = p.get("activeComponentId") if o.tag == "Solo" else None
        for ch in o.children:
            self._world(ch, o.world, o.opacity, o.visible and (active is None or ch.id == active))

    def world_point(self, oid, x=0.0, y=0.0):
        """Artboard coordinates of a point given in an object's own space (e.g. the middle of a hand)."""
        o = self.objs.get(oid)
        return o.world.transform_point(x, y) if o is not None else (self.width / 2, self.height / 2)

    def refresh(self):
        """Re-applies the current state (after changing overrides) without moving time forward."""
        self._apply()

    # --- drawing
    def draw(self, ctx, x, feet, scale, facing=1, origin=(300.0, 985.0)):
        """Draws the character with its feet at (x, feet). facing=-1 mirrors it to look left."""
        ctx.save()
        ctx.translate(x, feet)
        ctx.scale(scale * (1 if facing >= 0 else -1), scale)
        ctx.translate(-origin[0], -origin[1])
        base = ctx.get_matrix()
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        for o in reversed(self.shapes):  # the first shape in the file is the front-most
            if not o.visible or not o.paints:
                continue
            ctx.save()
            for cid in o.clips:
                src = self.objs.get(cid)
                if src is None:
                    continue
                ctx.set_matrix(src.world.multiply(base))
                _build_path(ctx, src.geoms)
                ctx.clip()
            ctx.set_matrix(o.world.multiply(base))
            for pt in o.paints:
                r, g, b, a = pt["color"]
                a *= o.opacity
                if a <= 0.001:
                    continue
                if pt["kind"] == "Fill":
                    _build_path(ctx, o.geoms)
                    ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD if pt["rule"] == "evenOdd" else cairo.FILL_RULE_WINDING)
                    if pt["feather"] and pt["feather"][0]:
                        self._inner_feather(ctx, o.geoms, (r, g, b, a), *pt["feather"][1:])
                    else:
                        ctx.set_source_rgba(r, g, b, a)
                        ctx.fill()
                else:
                    _build_path(ctx, o.geoms)
                    ctx.set_line_width(pt["width"])
                    ctx.set_line_cap({"round": cairo.LINE_CAP_ROUND, "square": cairo.LINE_CAP_SQUARE}.get(
                        pt["cap"], cairo.LINE_CAP_BUTT))
                    ctx.set_line_join({"round": cairo.LINE_JOIN_ROUND, "bevel": cairo.LINE_JOIN_BEVEL}.get(
                        pt["join"], cairo.LINE_JOIN_MITER))
                    ctx.set_source_rgba(r, g, b, a)
                    ctx.stroke()
            ctx.restore()
        ctx.restore()

    @staticmethod
    def _inner_feather(ctx, geoms, rgba, strength, ox, oy):
        """Soft inner shading: the colour shows inside the shape where the shape, shifted by the offset, isn't,
        with a soft edge about `strength` wide (light from the opposite side)."""
        ctx.save()
        ctx.clip()  # the path built by the caller = inside the shape
        ctx.push_group()
        ctx.set_source_rgba(*rgba)
        ctx.paint()
        ctx.set_operator(cairo.OPERATOR_DEST_OUT)
        ctx.translate(ox, oy)
        _build_path(ctx, geoms)
        ctx.set_source_rgba(0, 0, 0, 1)
        ctx.fill_preserve()
        steps = 6
        for i in range(steps, 0, -1):
            ctx.set_line_width(2 * strength * i / steps)
            ctx.set_source_rgba(0, 0, 0, 0.22)
            ctx.stroke_preserve()
        ctx.new_path()
        ctx.pop_group_to_source()
        ctx.paint()
        ctx.restore()
