"""Nightcap look: every frame of the recap (1080x1920, 30 fps).

Fight-poster style: black ground, poster-white Anton caps, one moon-yellow field (the top band),
square corners, hairline rules, scores on a centre axis with one square block per quarter won."""
import os, math
from PIL import Image, ImageDraw, ImageFont
from story import TEAM_COLORS

W, H, FPS = 1080, 1920, 30
FD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FILES = {"display": "Anton-Regular.ttf", "label": "Archivo-Bold.ttf", "body": "Archivo-Medium.ttf",
         "cond": "Archivo-ExtraBoldCondensed.ttf", "word": "Unbounded-SemiBold.ttf"}
_fc = {}


def F(size, kind="display"):
    k = (int(size), kind)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(os.path.join(FD, FILES[kind]), max(1, int(size)))
    return _fc[k]


BRAND = "nightcap"
HANDLE = "@nightcap.hoops"     # shown under the logo at the end
BG = (12, 12, 12)
WHITE = (245, 245, 240)
YELLOW = (255, 212, 0)
INK = (12, 12, 12)
MUTED = (179, 179, 173)
DIM = (138, 138, 132)
SLOT = (38, 38, 36)
RULE = (36, 36, 34)
HOVER = (23, 23, 21)
RED = (255, 51, 38)
GREY = MUTED


def tc(tri):
    return TEAM_COLORS.get(tri, (120, 120, 120))


def clamp(x): return max(0.0, min(1.0, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def back(x):
    x = clamp(x); c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def A(c, a=1.0):
    return tuple(c) + (int(255 * clamp(a)),)


def ctext(d, y, s, font, fill, x=None, anchor="mm"):
    d.text((W/2 if x is None else x, y), s, font=font, fill=fill, anchor=anchor)


def fit(d, s, size, maxw, kind="display"):
    while size > 16 and d.textlength(s, font=F(size, kind)) > maxw:
        size -= 2
    return F(size, kind)


def label(d, xy, s, size=30, fill=MUTED, a=1.0, anchor="lm", track=0.12):
    """Archivo Bold, tracked uppercase (the poster's small print)."""
    s = s.upper()
    f = F(size, "label")
    sp = size * track
    total = sum(d.textlength(ch, font=f) for ch in s) + sp * (len(s) - 1)
    x, y = xy
    if anchor[0] == "m": x -= total / 2
    elif anchor[0] == "r": x -= total
    for ch in s:
        d.text((x, y), ch, font=f, fill=A(fill, a), anchor="l" + anchor[1])
        x += d.textlength(ch, font=f) + sp
    return total


def rule(d, y, a=1.0, x0=60, x1=None):
    d.line([(x0, y), (x1 or W - 60, y)], fill=A(RULE, a), width=2)


def blocks(d, x, y, won, total, side, a=1.0, size=26, gap=6):
    """Quarter tape: one square per quarter, the won ones poster-white, stacking out from the axis."""
    for i in range(total):
        col = WHITE if i < won else SLOT
        bx = x - (i + 1) * size - i * gap if side == "left" else x + i * (size + gap)
        d.rectangle([bx, y - size / 2, bx + size, y + size / 2], fill=A(col, a))


def _base():
    return Image.new("RGB", (W, H), BG)


BASE = None


# ---------------------------------------------------------------- the billing row (score on the axis)
def billing(d, y, left, right, ls, rs, lwin, p=1.0, size=64, lq=None, rq=None, nq=4):
    """Team codes either side of the centre axis, scores against it, quarter blocks outward."""
    ax = W / 2
    lc, rc = (WHITE, DIM) if lwin else (DIM, WHITE)
    fs, fn = F(size), F(size + 14)
    sc_l, sc_r = str(ls), str(rs)
    d.text((ax - 26, y), sc_l, font=fn, fill=A(lc, p), anchor="rm")
    d.text((ax, y), "–", font=F(max(12, size - 10)), fill=A(DIM, p), anchor="mm")
    d.text((ax + 26, y), sc_r, font=fn, fill=A(rc, p), anchor="lm")
    xl = ax - 26 - max(d.textlength(sc_l, font=fn), d.textlength("000", font=fn)) - 40
    xr = ax + 26 + max(d.textlength(sc_r, font=fn), d.textlength("000", font=fn)) + 40
    d.text((xl, y), left, font=fs, fill=A(lc, p), anchor="rm")
    d.text((xr, y), right, font=fs, fill=A(rc, p), anchor="lm")
    if lq is not None:
        tl, tr = d.textlength(left, font=fs), d.textlength(right, font=fs)
        bs = int(size * 0.3)
        blocks(d, xl - tl - 24, y, lq, nq, "left", p, size=bs, gap=5)
        blocks(d, xr + tr + 24, y, rq, nq, "right", p, size=bs, gap=5)


# ---------------------------------------------------------------- scenes
def s_hook(d, t, sc):
    """Intro: every final of the night, billed like a fight card."""
    rows = sc["rows"]
    n = len(rows)
    p0 = ease(t / 0.35)
    ctext(d, 400, sc["title"], fit(d, sc["title"], 132, W - 120), A(WHITE, p0))
    label(d, (W / 2, 488), "Final scores", 30, YELLOW, p0, "mm")
    gap = min(170, 980 / max(n, 1))
    size = int(min(76, gap * 0.44))
    y0 = 600 + gap / 2
    y = y0
    for i, (wt, ws, lt, ls) in enumerate(rows):
        p = ease((t - 0.3 - i * 0.16) / 0.4)
        if p <= 0: continue
        y = y0 + i * gap
        rule(d, y - gap / 2, p)
        billing(d, y + (1 - p) * 30, wt, lt, ws, ls, True, p, size)
    if n and t > 0.3:
        rule(d, y0 + (n - 0.5) * gap, ease((t - 0.3 - n * 0.16) / 0.4))


def s_score(d, t, sc):
    """One game as a poster: names huge, the score on the axis with quarter blocks."""
    (at, an, asc), (ht, hn, hsc) = sc["rows"]
    win_left = at == sc["winner"]
    p0 = ease(t / 0.3)
    label(d, (60, 410), sc["label"], 28, MUTED, p0, "lm")
    label(d, (W - 60, 410), "Final", 28, YELLOW, p0, "rm")
    rule(d, 446, p0)
    for i, (tri, name, win) in enumerate([(at, an, win_left), (ht, hn, not win_left)]):
        p = ease((t - 0.15 - i * 0.15) / 0.45)
        if p <= 0: continue
        y = 600 + i * 230
        x = (1 - p) * (-W if i == 0 else W)
        f = fit(d, name, 220, W - 160)
        d.text((W / 2 + x, y), name, font=f, fill=A(WHITE if win else DIM, p), anchor="mm")
    if t > 0.5:
        p = ease((t - 0.5) / 0.5)
        n1 = int(asc * ease((t - 0.5) / 1.2)); n2 = int(hsc * ease((t - 0.5) / 1.2))
        rule(d, 990, p)
        billing(d, 1090, at, ht, n1, n2, win_left, p, 96, sc.get("aq"), sc.get("hq"), sc.get("nq", 4))
        rule(d, 1190, p)
    if t > 2.0:
        p = clamp(back((t - 2.0) / 0.35))
        f = F(58)
        tw = d.textlength(sc["badge"], font=f)
        d.rectangle([(W - tw) / 2 - 30, 1258, (W + tw) / 2 + 30, 1342], fill=A(YELLOW, p))
        ctext(d, 1300, sc["badge"], f, A(INK, p))


def s_player(d, t, sc):
    a = ease(t / 0.3)
    label(d, (W / 2, 412), sc["team_name"], 30, YELLOW, a, "mm")
    ctext(d, 486, sc["name"], fit(d, sc["name"], 100, W - 120), A(WHITE, a))
    num = sc["number"]
    if isinstance(num, int):
        txt, size = str(int(num * ease((t - 0.2) / 1.1))), 430
    else:
        txt, size = str(num), 250
    s = clamp(back((t - 0.2) / 0.5))
    ctext(d, 770, txt, fit(d, txt, int(size * (0.75 + 0.25 * s)), W - 80), A(WHITE))
    label(d, (W / 2, 985), sc["unit"], 40, MUTED, ease((t - 0.4) / 0.3), "mm", 0.16)
    chips = sc["chips"]
    if not chips: return
    bw = min(300, (W - 120 - 12 * (len(chips) - 1)) / len(chips))
    x = (W - (bw * len(chips) + 12 * (len(chips) - 1))) / 2
    for i, c in enumerate(chips):
        p = ease((t - 1.0 - i * 0.15) / 0.3)
        if p > 0:
            yy = 1120 + (1 - p) * 30
            d.rectangle([x, yy - 50, x + bw, yy + 50], outline=A(RULE, p), width=2, fill=A(HOVER, p))
            d.text((x + bw / 2, yy), c, font=fit(d, c, 54, bw - 24), fill=A(WHITE, p), anchor="mm")
        x += bw + 12


def s_quarters(d, t, sc):
    p0 = ease(t / 0.3)
    ctext(d, 410, sc["title"], fit(d, sc["title"], 88, W - 120), A(WHITE, p0))
    rule(d, 470, p0)
    wp, lp = sc["wp"], sc["lp"]
    nq = len(wp)
    maxv = max(wp + lp) + 3
    base_y, bw = 1080, 64 if nq <= 4 else 46
    span = (W - 160) / nq
    flip = 2.4
    for j, (nm, col) in enumerate([(sc["wname"], WHITE), (sc["lname"], DIM)]):
        x = 280 + j * 300
        d.rectangle([x, 518, x + 30, 548], fill=A(col, p0))
        label(d, (x + 46, 533), nm, 28, MUTED, p0, "lm")
    for i in range(nq):
        cx = 80 + span * (i + 0.5)
        p = ease((t - 0.3 - i * 0.2) / 0.5)
        hl = i == sc["hl"] and t > flip
        for j, (v, base_col) in enumerate([(wp[i], WHITE), (lp[i], DIM)]):
            h = 440 * v / maxv * p
            x = cx - bw - 6 + j * (bw + 12)
            col = YELLOW if (hl and j == 0) else base_col
            dim = 1.0 if (i == sc["hl"] or t < flip) else 0.35
            d.rectangle([x, base_y - h, x + bw, base_y], fill=A(tuple(int(c * dim) for c in col)))
            if p > 0.9:
                d.text((x + bw / 2, base_y - h - 32), str(v), font=F(46), fill=A(WHITE, dim), anchor="mm")
        label(d, (cx, base_y + 48), f"Q{i+1}" if i < 4 else "OT", 30, YELLOW if hl else MUTED, 1, "mm")
    rule(d, base_y + 1)
    if t > 0.9:
        txt = sc["pre"] if t < flip else sc["post"]
        ctext(d, 1290, txt, fit(d, txt, 88, W - 100), A(WHITE if t < flip else YELLOW, ease((t - 0.9) / 0.3)))


def s_results(d, t, sc):
    ctext(d, 420, "AROUND THE LEAGUE", F(100), A(WHITE, ease(t / 0.3)))
    n = len(sc["rows"])
    gap = min(120, 900 / max(n, 1))
    for i, (wt, ws, lt, ls) in enumerate(sc["rows"]):
        p = ease((t - 0.3 - i * 0.12) / 0.35)
        if p <= 0: continue
        y = 560 + i * gap + gap / 2
        rule(d, y - gap / 2, p)
        billing(d, y, wt, lt, ws, ls, True, p, int(min(60, gap * 0.45)))


def s_outro(d, t, sc):
    games = sc["tonight"]
    n = len(games)
    p0 = ease(t / 0.4)
    ctext(d, 420, "TONIGHT" if games else "SEE YOU TOMORROW", F(150), A(WHITE, p0))
    if games:
        label(d, (W / 2, 522), f"{n} game{'s' if n != 1 else ''} · times ET", 28, YELLOW, p0, "mm")
    gap = min(118, 960 / max(n, 1))
    fs = int(min(64, gap * 0.52))
    for i, g in enumerate(games):
        pp = ease((t - 0.25 - i * 0.1) / 0.35)
        y = 600 + gap / 2 + i * gap
        rule(d, y - gap / 2, pp)
        d.text((W / 2 - 30, y), g["away"], font=F(fs), fill=A(WHITE, pp), anchor="rm")
        d.text((W / 2, y), "@", font=F(max(12, fs - 18), "label"), fill=A(DIM, pp), anchor="mm")
        d.text((W / 2 + 30, y), g["home"], font=F(fs), fill=A(WHITE, pp), anchor="lm")
        label(d, (W - 60, y), g["et"], 26, MUTED, pp, "rm")
    if n:
        rule(d, 600 + n * gap, ease((t - 0.25 - n * 0.1) / 0.35))


def moon_mark(size, phase=1.0, rot=0.0):
    """The Nightcap mark: a basketball cut into a crescent. phase 0 = full ball, 1 = crescent."""
    S = 4 * max(size, 8)
    k = S / 32
    ball = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(ball)
    bd.ellipse([3 * k, 3 * k, 29 * k, 29 * k], fill=YELLOW + (255,))
    lw = max(2, int(1.6 * k))
    bd.line([(3 * k, 16.5 * k), (29 * k, 16.5 * k)], fill=INK + (255,), width=lw)
    bd.line([(16 * k, 3 * k), (16 * k, 29 * k)], fill=INK + (255,), width=lw)
    bd.arc([2.8 * k, 6.4 * k, 11.6 * k, 26.6 * k], -90, 90, fill=INK + (255,), width=lw)
    if rot:
        ball = ball.rotate(rot, resample=Image.BICUBIC)
    cut = Image.new("L", (S, S), 255)
    cd = ImageDraw.Draw(cut)
    cx, cy = 21.5 + (1 - phase) * 20, 11 - (1 - phase) * 20  # night slides in from the top right
    cd.ellipse([(cx - 11) * k, (cy - 11) * k, (cx + 11) * k, (cy + 11) * k], fill=0)
    alpha = Image.composite(ball.split()[3], Image.new("L", (S, S), 0), cut)
    ball.putalpha(alpha)
    return ball.resize((size, size), Image.LANCZOS)


def s_logo(d, t, sc):
    """Animated Nightcap logo: the ball spins in, night falls on it, the wordmark types on."""
    im = d._image
    cy = 820
    pb = clamp(back(t / 0.5))
    if t > 0:
        size = max(8, int(430 * max(0.05, pb)))
        mk = moon_mark(size, phase=ease((t - 0.45) / 0.6), rot=(1 - ease(t / 0.8)) * 220)
        im.paste(mk, (int(W / 2 - mk.width / 2), int(cy - 170 - mk.height / 2)), mk)
    word = BRAND
    n = min(len(word), int(len(word) * clamp((t - 0.9) / 0.6)) + 1) if t > 0.9 else 0
    if n:
        f = F(150, "word")
        full = d.textlength(word, font=f)
        d.text((W / 2 - full / 2, cy + 200), word[:n], font=f, fill=A(WHITE), anchor="lm")
    if t > 1.7:
        p = ease((t - 1.7) / 0.4)
        label(d, (W / 2, cy + 340), "Last night's games · every morning", 30, MUTED, p, "mm", 0.14)
        f = F(50)
        tw = d.textlength(HANDLE.upper(), font=f)
        d.rectangle([W / 2 - tw / 2 - 36, cy + 400, W / 2 + tw / 2 + 36, cy + 480], fill=A(YELLOW, p))
        ctext(d, cy + 440, HANDLE.upper(), f, A(INK, p))


DRAW = {"hook": s_hook, "score": s_score, "player": s_player, "quarters": s_quarters,
        "results": s_results, "outro": s_outro, "logo": s_logo}

# player panel layout: graphic region squeezed under the footage
PW, PH, PY = 1080, 614, 262
REG = (380, 1180)
TGT = (900, 1550)


def header(d, date_label, tg, total):
    """The one yellow field: a full-bleed band with the wordmark, the date and the progress line."""
    d.rectangle([0, 0, W, 118], fill=A(YELLOW))
    d.text((60, 62), BRAND, font=F(46, "word"), fill=A(INK), anchor="lm")
    label(d, (W - 60, 62), date_label, 30, INK, 1, "rm", 0.12)
    d.rectangle([0, 118, int(W * tg / total), 126], fill=A(WHITE))


def subtitle(d, text, t, base):
    if not text: return
    a = ease(t / 0.25)
    f = F(52, "label")
    lines, cur = [], ""
    for w_ in text.split():
        test = (cur + " " + w_).strip()
        if d.textlength(test, font=f) > W - 180:
            lines.append(cur); cur = w_
        else:
            cur = test
    lines.append(cur)
    y = base - (len(lines) - 1) * 38
    for ln in lines:
        tw = d.textlength(ln, font=f)
        d.rectangle([(W - tw) / 2 - 22, y - 40, (W + tw) / 2 + 22, y + 38], fill=(0, 0, 0, int(225 * a)))
        ctext(d, y, ln, f, A(WHITE, a))
        y += 84


def stamp(layer, text, t, st, y):
    if t <= st: return
    pp = back((t - st) / 0.3)
    sz = 1 + (1 - clamp(pp)) * 0.8
    sl = Image.new("RGBA", (W, 320), (0, 0, 0, 0))
    ld = ImageDraw.Draw(sl)
    f = F(int(150 * sz))
    tw = ld.textlength(text, font=f)
    ld.rectangle([(W - tw) / 2 - 34, 160 - 100 * sz, (W + tw) / 2 + 34, 160 + 100 * sz], fill=(0, 0, 0, 140),
                 outline=RED + (255,), width=14)
    ld.text((W / 2, 160), text, font=f, fill=RED + (255,), anchor="mm")
    sl = sl.rotate(-5, resample=Image.BICUBIC)
    layer.paste(sl, (0, y), sl)


def frame(sc, t, tg, total, date_label, clip=None, first=False):
    global BASE
    if BASE is None: BASE = _base()
    mode = sc.get("clip") if clip is not None else None
    if mode == "bg":
        im = Image.blend(clip, Image.new("RGB", (W, H), BG), 0.66)
    else:
        im = BASE.copy()
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d._image = layer
    DRAW[sc["type"]](d, t, sc)
    panel = mode == "panel"
    if panel:
        reg = layer.crop((0, REG[0], W, REG[1]))
        s = (TGT[1] - TGT[0]) / (REG[1] - REG[0])
        reg = reg.resize((int(W * s), TGT[1] - TGT[0]), Image.LANCZOS)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.paste(reg, ((W - reg.width) // 2, TGT[0]), reg)
        d = ImageDraw.Draw(layer)
        x = 40 + int((1 - ease(t / 0.35)) * -W)
        ImageDraw.Draw(im).rectangle([x - 4, PY - 4, x + PW - 76, PY + PH - 42], fill=WHITE)
        im.paste(clip.resize((PW - 80, PH - 46), Image.LANCZOS), (x, PY))
    if sc.get("stamp"):
        st = max(1.2, sc["dur"] - 1.3)
        stamp(layer, sc["stamp"], t, st, PY + 120 if panel else 1150)
    if sc["type"] != "logo":
        header(d, date_label, tg, total)
    if sc["type"] not in ("hook", "logo"):
        subtitle(d, sc["sub"], t, 1690 if panel else 1600)
    im.paste(layer, (0, 0), layer)
    if t < 0.10 and not first:
        im = Image.blend(im, Image.new("RGB", (W, H), YELLOW), (1 - t / 0.10) * 0.18)
    return im
