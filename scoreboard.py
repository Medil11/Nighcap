"""Read the score bug in a recording, then use the NBA play-by-play to know who scored each basket you recorded.

Each change of score on screen is matched to the play-by-play action that produced that exact score,
which names the player and the kind of shot (dunk, three, layup…). The play itself happened just before
the score bug changed, so that is where a player's clip is cut.
"""
import os, re, json, subprocess
import numpy as np
from PIL import Image

_ocr = None


def ocr():
    global _ocr
    if _ocr is None:
        import logging
        logging.getLogger("RapidOCR").setLevel(logging.ERROR)
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    return _ocr


def grab(path, t, box=None, scale=1.0):
    vf = []
    if box:
        x0, y0, x1, y1 = box
        vf.append(f"crop={x1-x0}:{y1-y0}:{x0}:{y0}")
    if scale != 1.0:
        vf.append(f"scale=iw*{scale}:ih*{scale}")
    cmd = ["ffmpeg", "-loglevel", "quiet", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1"]
    if vf: cmd += ["-vf", ",".join(vf)]
    cmd += ["-f", "image2pipe", "-vcodec", "png", "-"]
    out = subprocess.run(cmd, capture_output=True).stdout
    if not out: return None
    import io
    return Image.open(io.BytesIO(out)).convert("RGB")


def read(img):
    res, _ = ocr()(np.array(img))
    out = []
    for item in res or []:
        box, text, conf = item[0], str(item[1]), item[2]
        xs = [p[0] for p in box]; ys = [p[1] for p in box]
        try: conf = float(conf)
        except (TypeError, ValueError): conf = 0.0
        out.append({"text": text.strip(), "conf": conf, "x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys),
                    "cx": (min(xs) + max(xs)) / 2, "cy": (min(ys) + max(ys)) / 2})
    return out


def is_score(s):
    return re.fullmatch(r"\d{1,3}", s) is not None and int(s) <= 200


def locate(path, dur, tri_a, tri_b, ranges=None):
    """Find where the two scores sit on screen. Returns dict with left team, crop box and score x-centres."""
    ranges = ranges or [[0.0, dur]]
    total = sum(b - a for a, b in ranges)

    def at(frac):
        x = total * frac
        for a, b in ranges:
            if x <= b - a: return a + x
            x -= b - a
        return ranges[-1][1]
    first = grab(path, at(0.5))
    if first is None: return None
    W, H = first.size
    y_top = int(H * 0.72)
    votes = []
    for frac in (0.2, 0.35, 0.5, 0.6, 0.7, 0.8, 0.88):
        im = grab(path, at(frac), (0, y_top, W, H))
        if im is None: continue
        toks = read(im)
        tris = {}
        for t in toks:  # OCR can glue a logo or digit to the code ("3MEM")
            up = re.sub(r"[^A-Z]", "", t["text"].upper())
            for tri in (tri_a, tri_b):
                if up == tri or (len(up) <= 6 and up.endswith(tri)):
                    tris[tri] = t
        nums = [t for t in toks if is_score(t["text"])]
        if len(tris) < 2 or len(nums) < 2: continue
        ta, tb = tris[tri_a], tris[tri_b]
        left, right = (tri_a, tri_b) if ta["cx"] < tb["cx"] else (tri_b, tri_a)
        lx, rx = min(ta["cx"], tb["cx"]), max(ta["cx"], tb["cx"])
        # the scores: the largest-font numbers between the two team labels
        between = [n for n in nums if lx - 40 < n["cx"] < rx + 40]
        if len(between) < 2: continue
        between.sort(key=lambda n: -(n["y1"] - n["y0"]))
        big = sorted(between[:3], key=lambda n: n["cx"])
        sl, sr = big[0], big[-1]
        votes.append((left, right, sl, sr))
    if not votes: return None
    left, right, sl, sr = votes[len(votes) // 2]
    def box(t):
        h = t["y1"] - t["y0"]
        half = max((t["x1"] - t["x0"]) / 2, h * 0.95) + 8
        return (int(t["cx"] - half), int(y_top + t["y0"] - 6), int(t["cx"] + half), int(y_top + t["y1"] + 6))
    return {"left": left, "right": right, "lbox": box(sl), "rbox": box(sr)}


def track(path, dur, loc, step=0.25, cache=None, ss=None, length=None):
    """Score readings over time: list of (t, left, right), None where unreadable. ~15 ms per reading."""
    if cache and os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(path):
        return json.load(open(cache))
    rec = ocr().text_recognizer
    (a0, b0, a1, b1), (c0, d0, c1, d1) = loc["lbox"], loc["rbox"]
    x0, y0, x1, y1 = min(a0, c0) // 2 * 2, min(b0, d0) // 2 * 2, max(a1, c1), max(b1, d1)
    w, h = (x1 - x0 + 1) // 2 * 2, (y1 - y0 + 1) // 2 * 2  # even sizes, or ffmpeg rounds and frames slip
    pre = ["-ss", f"{ss:.2f}", "-t", f"{length:.2f}"] if ss is not None else []
    p = subprocess.Popen(["ffmpeg", "-loglevel", "quiet"] + pre + ["-i", path, "-vf", f"fps={1/step},crop={w}:{h}:{x0}:{y0}",
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    n, out, k = w * h * 3, [], 0
    while True:
        b = p.stdout.read(n)
        if len(b) < n: break
        fr = np.frombuffer(b, np.uint8).reshape(h, w, 3)
        L = np.ascontiguousarray(fr[b0 - y0:b1 - y0, a0 - x0:a1 - x0])
        R = np.ascontiguousarray(fr[d0 - y0:d1 - y0, c0 - x0:c1 - x0])
        res = rec([L, R])
        res = res[0] if isinstance(res, tuple) else res
        vals = []
        for item in list(res)[:2]:
            text, conf = str(item[0]).strip(), item[1]
            try: conf = float(conf)
            except (TypeError, ValueError): conf = 0.0
            vals.append(int(text) if is_score(text) and conf > 0.4 else None)
        while len(vals) < 2: vals.append(None)
        out.append((round(k * step, 2), vals[0], vals[1]))
        k += 1
    if cache:
        json.dump(out, open(cache, "w"))
    return out


SUFFIX = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}


def name_key(name):
    toks = [t for t in re.split(r"\s+", (name or "").strip().lower()) if t and t not in SUFFIX]
    return toks[-1].replace(".", "") if toks else ""


def segments(readings, final_left, final_right, need=3):
    """Stretches of video where one score shows steadily: list of [left, right, t_start, t_end]."""
    ok = [(t, l, r) for t, l, r in readings if l is not None and r is not None and l <= final_left and r <= final_right]
    segs = []
    i = 0
    while i < len(ok):
        t, l, r = ok[i]
        j = i
        while j + 1 < len(ok) and (ok[j + 1][1], ok[j + 1][2]) == (l, r):
            j += 1
        if j - i + 1 >= need:
            if segs and (segs[-1][0], segs[-1][1]) == (l, r) and t - segs[-1][3] < 8:
                segs[-1][3] = ok[j][0]          # same score again after a misread: extend
            else:
                segs.append([l, r, t, ok[j][0]])
        i = j + 1
    return segs


def events(segs, pbp, left_is_away):
    """Each steady score on screen ends with the next basket of the game: the play-by-play says whose.
    Returns [{t, player, type, sub, desc}] where t is about when the ball goes in."""
    nxt = {}
    prev = (0, 0)
    for a in pbp:
        try:
            s = (int(a.get("scoreAway")), int(a.get("scoreHome")))
        except (TypeError, ValueError):
            continue
        if s != prev:
            if a.get("shotResult") == "Made" or a.get("actionType") in ("2pt", "3pt", "freethrow"):
                nxt.setdefault(prev, a)
            prev = s
    out = []
    for k, (l, r, t0, t1) in enumerate(segs):
        state = (l, r) if left_is_away else (r, l)
        a = nxt.get(state)
        if not a or t1 - t0 < 1.0:
            continue
        nl, nr = (int(a["scoreAway"]), int(a["scoreHome"])) if left_is_away else (int(a["scoreHome"]), int(a["scoreAway"]))
        gap = segs[k + 1][2] - t1 if k + 1 < len(segs) else 0
        shown_next = k + 1 < len(segs) and (segs[k + 1][0], segs[k + 1][1]) == (nl, nr) and gap < 3
        if shown_next or gap <= 2.5:
            t = t1 - (0.8 if shown_next else 0.6)
        else:
            t = t1 + min(gap * 0.45, 4.0)   # score bug hidden (close-up / replay): the play is in that stretch
        out.append({"t": round(t, 2), "player": name_key(a.get("playerName") or a.get("playerNameI")),
                    "personId": a.get("personId"), "type": a.get("actionType", ""),
                    "sub": (a.get("subType") or "").lower(), "desc": a.get("description", ""), "sure": shown_next})
    return out


def best_event(evts, last_name, used, window=4.0):
    """A player's best basket on screen: dunks, then threes, then other shots; free throws last."""
    key = name_key(last_name)
    mine = [e for e in evts if e["player"] == key and all(abs(e["t"] - u) > window for u in used)]
    def rank(e):
        if e["type"] == "freethrow": return 9
        r = 0 if ("dunk" in e["sub"] or "dunk" in e["desc"].lower()) else 1 if e["type"] == "3pt" else 2
        return r - (0.5 if e["sure"] else 0)
    mine.sort(key=lambda e: (rank(e), -e["t"]))
    return mine[0] if mine else None


# ---------------------------------------------------------------- nightly recap: one video, many games
def split_by_game(path, dur, games, step=2.0, cache=None):
    """Which parts of a recording belong to which game, from the team codes / names on the score bug.
    games: {key: (tri_away, tri_home, name_away, name_home)}. Returns {key: [[t0, t1], ...]}."""
    if cache and os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(path):
        return json.load(open(cache))
    probe = grab(path, min(dur / 2, 30))
    if probe is None: return {}
    W, H = probe.size
    y0 = int(H * 0.70) // 2 * 2
    sw, sh = 960, int((H - y0) * 960 / W) // 2 * 2
    p = subprocess.Popen(["ffmpeg", "-loglevel", "quiet", "-i", path, "-vf",
                          f"fps={1/step},crop={W}:{H - y0}:0:{y0},scale={sw}:{sh}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdout=subprocess.PIPE)
    want = {}
    for key, (ta, th, na, nh) in games.items():
        for w in {ta, th, na.upper(), nh.upper()}:
            if w: want.setdefault(w, set()).add(key)
    labels, k, n = [], 0, sw * sh * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n: break
        img = np.frombuffer(b, np.uint8).reshape(sh, sw, 3)
        hits = {}
        for tok in read(img):
            up = re.sub(r"[^A-Z]", "", tok["text"].upper())
            for w, keys in want.items():
                if up == w or (len(w) == 3 and len(up) <= 6 and up.endswith(w)) or (len(w) > 4 and w in up):
                    for kk in keys:
                        hits[kk] = hits.get(kk, 0) + 1
        best = max(hits, key=hits.get) if hits else None
        labels.append((round(k * step, 2), best))
        k += 1
    # fill short gaps (close-ups, replays) between samples of the same game
    out = {}
    last_key, last_t, run_start = None, None, None
    for t, key in labels:
        if key is None:
            continue
        if key == last_key and t - last_t <= 60:  # same game on both sides of a close-up/replay stretch
            out[key][-1][1] = t + step / 2
        else:
            out.setdefault(key, []).append([max(0.0, t - step / 2), t + step / 2])
        last_key, last_t = key, t
    # widen each part a little: highlights start before the score bug appears
    for key, rs in out.items():
        out[key] = [[max(0.0, a - 3.0), min(dur, b + 2.0)] for a, b in rs if b - a >= 4.0]
    out = {k: v for k, v in out.items() if v}
    if cache:
        json.dump(out, open(cache, "w"))
    return out


def track_ranges(path, loc, ranges, step=0.25):
    """track() over several parts of one recording; times stay those of the full recording."""
    out = []
    for a, b in ranges:
        for t, l, r in track(path, b - a, loc, step=step, ss=a, length=b - a):
            out.append((round(a + t, 2), l, r))
    return out
