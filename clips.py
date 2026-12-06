"""Match your screen recordings to games and pick which moments go where.

Exact picks (optional) go in clips.txt inside the recordings folder, one per line:
    SAS-DAL  flagg     3:26
    SAS-DAL  hook      3:21
    ATL-PHI  johnson   2:00
Keys: a player's last name (lowercase), or score / quarters / hook / outro.
Anything without a line is picked automatically.
"""
import os, re, subprocess, json

VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
ALIASES = {"PHI": ["sixers", "philly"], "DAL": ["mavs"], "CLE": ["cavs"], "MIN": ["wolves", "twolves"],
           "POR": ["blazers"], "GSW": ["dubs", "golden"], "LAL": ["lakers"], "LAC": ["clips"],
           "OKC": ["okc"], "NOP": ["pels"], "SAS": ["spurs"], "BKN": ["nets"], "NYK": ["ny"],
           "WAS": ["wiz"], "CHA": ["hornets"], "SAC": ["kings"], "DEN": ["nugs"], "MEM": ["grizz"],
           "ORL": ["magic"], "UTA": ["jazz"], "IND": ["pacers"], "HOU": ["rockets"], "TOR": ["raps"]}


def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def cuts(path, cache):
    """Camera-cut times, found with ffmpeg's scene detection (cached)."""
    cp = os.path.join(cache, "cuts_" + re.sub(r"\W", "_", os.path.basename(path)) + ".json")
    if os.path.exists(cp) and os.path.getmtime(cp) > os.path.getmtime(path):
        return json.load(open(cp))
    print(f"  scanning {os.path.basename(path)} for camera cuts…")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-vf", "scale=320:-1,select='gt(scene,0.30)',showinfo",
                        "-an", "-f", "null", "-"], capture_output=True, text=True)
    ts = [float(m) for m in re.findall(r"pts_time:([\d.]+)", r.stderr)]
    json.dump(ts, open(cp, "w"))
    return ts


def parse_time(s):
    parts = [float(x) for x in s.split(":")]
    sec = 0
    for p in parts:
        sec = sec * 60 + p
    return sec


def find_recordings(folder, games):
    """game key ('AWY-HOM') -> file path, matched on tricodes, team names or cities in the file name."""
    if not folder or not os.path.isdir(folder):
        return {}
    files = [f for f in os.listdir(folder) if f.lower().endswith(VIDEO_EXT)]
    out = {}
    for g in games:
        a, h = g["teams"]["away"], g["teams"]["home"]
        key = f'{a["tri"]}-{h["tri"]}'
        def hit(name, t):
            n = name.lower()
            toks = re.split(r"[^a-z0-9]+", n)
            return (t["tri"].lower() in toks or t["name"].lower() in n or
                    (t["city"] and t["city"].lower().split()[-1] in n) or
                    t["name"].lower().rstrip("s") in n or
                    any(al in toks or (len(al) > 4 and al in n) for al in ALIASES.get(t["tri"], [])))
        for f in files:
            if hit(f, a) and hit(f, h):
                out[key] = os.path.join(folder, f)
                break
    return out


def read_overrides(folder):
    p = os.path.join(folder or "", "clips.txt")
    o = {}
    if folder and os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.split("#")[0].strip()
            if not line: continue
            parts = line.split()
            if len(parts) >= 3:
                o[(parts[0].upper(), parts[1].lower())] = parse_time(parts[2])
    return o


def assign(scenes, folder, games, cache, sample_dir=None):
    """Sets scene['src'], scene['start'] (and scene['how']) where footage is available."""
    import data, scoreboard as sb
    recs = find_recordings(folder, games)
    over = read_overrides(folder)
    gmap = {f'{g["teams"]["away"]["tri"]}-{g["teams"]["home"]["tri"]}': g for g in games}
    ranges_of = {}
    if folder and os.path.isdir(folder):
        others = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
                  if f.lower().endswith(VIDEO_EXT) and os.path.join(folder, f) not in recs.values()]
        need = {k: g for k, g in gmap.items() if k not in recs}
        for path in others:
            if not need: break
            print(f"  splitting {os.path.basename(path)} by game (one-time, a few minutes)…")
            spec = {k: (g["teams"]["away"]["tri"], g["teams"]["home"]["tri"], g["teams"]["away"]["name"], g["teams"]["home"]["name"])
                    for k, g in need.items()}
            parts = sb.split_by_game(path, probe_duration(path), spec,
                                     cache=os.path.join(cache, "split_" + re.sub(r"\W", "_", os.path.basename(path)) + ".json"))
            for k, rs in parts.items():
                if k in need:
                    recs[k], ranges_of[k] = path, rs
                    need.pop(k)
                    m0, s0 = divmod(int(rs[0][0]), 60)
                    print(f"    {k}: from {m0}:{s0:02d} ({int(sum(b - a for a, b in rs))} s)")
        for k in need:
            print(f"    {k}: not found in the recordings: graphics only for this game")
    if not recs:
        return recs
    info = {}
    for key, path in recs.items():
        g = gmap[key]
        fdur = probe_duration(path)
        rng = ranges_of.get(key) or [[0.0, fdur]]
        dur = fdur
        cs = cuts(path, cache)
        noisy = []
        for i, c in enumerate(cs):
            burst = [x for x in cs[i:] if x - c <= 2.0]
            if len(burst) >= 4:
                noisy.append((c - 1.0, burst[-1] + 5.0))
        evts = []
        a, h = g["teams"]["away"], g["teams"]["home"]
        base = os.path.join(cache, "sb_" + re.sub(r"\W", "_", os.path.basename(path)) + ("_" + key if key in ranges_of else ""))
        try:
            if os.path.exists(base + "_loc.json") and os.path.getmtime(base + "_loc.json") > os.path.getmtime(path):
                loc = json.load(open(base + "_loc.json"))
            else:
                print(f"  finding the scoreboard in {os.path.basename(path)}…")
                loc = sb.locate(path, dur, a["tri"], h["tri"], rng)
                json.dump(loc, open(base + "_loc.json", "w"))
            if loc:
                print(f"  reading the score through {os.path.basename(path)}…")
                if key in ranges_of:
                    tp = base + "_track.json"
                    if os.path.exists(tp) and os.path.getmtime(tp) > os.path.getmtime(path):
                        rd = json.load(open(tp))
                    else:
                        rd = sb.track_ranges(path, loc, rng)
                        json.dump(rd, open(tp, "w"))
                else:
                    rd = sb.track(path, dur, loc, cache=base + "_track.json")
                left_is_away = loc["left"] == a["tri"]
                fl, fr = (a["score"], h["score"]) if left_is_away else (h["score"], a["score"])
                pbp = g.get("pbp") or data.load_pbp(g["id"], sample_dir)
                if pbp:
                    evts = sb.events(sb.segments(rd, fl, fr), pbp, left_is_away)
                    who = sorted({e["player"] for e in evts})
                    print(f"    {len(evts)} baskets identified ({', '.join(who[:8])}{'…' if len(who) > 8 else ''})")
            else:
                print(f"  ! couldn't find the scoreboard in {os.path.basename(path)}: clips there are guesses")
        except Exception as e:
            import traceback
            print(f"  ! scoreboard reading failed in {os.path.basename(path)}: {e!r}")
            traceback.print_exc()
        inr = lambda x, rng=rng: any(a + 0.5 < x < b - 1.0 for a, b in rng)
        info[key] = {"path": path, "dur": dur, "cuts": [c for c in cs if 1.0 < c < dur - 8 and inr(c)],
                     "used": list(noisy), "evts": [e for e in evts if inr(e["t"])], "used_t": [], "ranges": rng}
    star = None
    if scenes and scenes[0]["type"] == "hook":
        star = scenes[0].get("star_last")
    # players first (they need specific plays), then the backgrounds
    order = sorted(range(len(scenes)), key=lambda i: 0 if scenes[i].get("clip") == "panel" else 1)
    target = {"hook": 0.93, "score": 0.15, "quarters": 0.80, "outro": 0.97}
    panel_n = {}
    for i in order:
        sc = scenes[i]
        key = sc.get("game")
        if not sc.get("clip") or key not in info:
            continue
        r = info[key]
        ck = sc.get("clip_key", "")
        lead = 0.45 * sc["dur"]  # put the moment the ball goes in a little before mid-scene
        how = "guess"
        if (key, ck) in over:
            st, how = over[(key, ck)] - lead, "clips.txt"
        else:
            e = None
            if sc["clip"] == "panel":
                e = sb_best(r, ck)
            elif ck in ("hook", "outro", "quarters") and r["evts"]:
                if ck == "hook" and star:
                    import scoreboard as sb
                    # the star's play, even if his card reuses it later: the opening line is about him
                    e = sb_best(r, star) or sb.best_event(r["evts"], star, [])
                e = e or sb_any(r, late=ck != "hook")
            if e:
                st, how = e["t"] - lead, f'{e["player"]} {e["sub"] or e["type"]}'.strip()
                r["used_t"].append(e["t"])
            elif sc["clip"] == "panel":
                # no basket of his on screen: show the full stat card, never someone else's play
                continue
            else:
                st = pick(r, target.get(ck, 0.5), sc["dur"])
        # keep the clip inside this game's part of the recording
        end = r["dur"] - 7.5 if len(r["ranges"]) == 1 and r["ranges"][0][0] == 0 else None
        part = min(r["ranges"], key=lambda ab: 0 if ab[0] <= st <= ab[1] else min(abs(st - ab[0]), abs(st - ab[1])))
        lo, hi = part[0], (min(part[1], end) if end else part[1])
        st = max(0.0, max(lo, min(st, hi - sc["dur"])))
        r["used"].append((st, st + sc["dur"]))
        sc["src"], sc["start"], sc["how"] = r["path"], round(st, 2), how
    return recs


def sb_any(r, late=False):
    """Best unused basket of anyone: dunks and threes first (latest first for endings)."""
    import scoreboard as sb
    free = [e for e in r["evts"] if all(abs(e["t"] - u) > 4.0 for u in r["used_t"]) and e["type"] != "freethrow"]
    if not free: return None
    free.sort(key=lambda e: (0 if "dunk" in e["sub"] else 1 if e["type"] == "3pt" else 2, -e["t"] if late else -e["t"]))
    return free[0]


def sb_best(r, last):
    import scoreboard as sb
    return sb.best_event(r["evts"], last, r["used_t"]) if r["evts"] else None


def pick(r, frac, dur):
    total = sum(b - a for a, b in r["ranges"])
    x, want = total * frac, r["ranges"][-1][1]
    for a, b in r["ranges"]:
        if x <= b - a:
            want = a + x
            break
        x -= b - a
    cands = r["cuts"] or [want]
    def free(s):
        return all(s + dur <= a or s >= b for a, b in r["used"])
    def busy(s):  # many cuts = replay wipes, title cards, transitions
        return sum(1 for c in r["cuts"] if s + 0.3 < c < s + dur)
    order = sorted(cands, key=lambda c: abs(c - want) + 6 * max(0, busy(c + 0.1) - 1))
    for c in order:
        s = c + 0.1
        if free(s):
            return s
    s = want
    while not free(s) and s > 0:
        s -= 1.0
    return max(0.0, s)
