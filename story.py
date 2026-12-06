"""Turn last night's box scores into scenes: what to show and what the narrator says."""

TEAM_COLORS = {
    "ATL": (224, 58, 62), "BOS": (0, 122, 51), "BKN": (200, 200, 200), "CHA": (0, 120, 140),
    "CHI": (206, 17, 65), "CLE": (134, 0, 56), "DAL": (0, 100, 177), "DEN": (254, 197, 36),
    "DET": (200, 16, 46), "GSW": (255, 199, 44), "HOU": (206, 17, 65), "IND": (253, 187, 48),
    "LAC": (200, 16, 46), "LAL": (253, 185, 39), "MEM": (93, 118, 169), "MIA": (152, 0, 46),
    "MIL": (0, 71, 27), "MIN": (35, 97, 146), "NOP": (180, 151, 90), "NYK": (245, 132, 38),
    "OKC": (0, 125, 195), "ORL": (0, 125, 197), "PHI": (0, 107, 182), "PHX": (229, 95, 32),
    "POR": (224, 58, 62), "SAC": (91, 43, 130), "SAS": (196, 206, 212), "TOR": (206, 17, 65),
    "UTA": (117, 59, 189), "WAS": (227, 24, 55),
}

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
       "sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
ORD = {1: "first", 2: "second", 3: "third", 4: "fourth"}
COUNT = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight",
         9: "Nine", 10: "Ten", 11: "Eleven", 12: "Twelve", 13: "Thirteen", 14: "Fourteen", 15: "Fifteen"}


import os
_NICK = None


def nicknames():
    global _NICK
    if _NICK is None:
        _NICK = {}
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nicknames.txt")
        if os.path.exists(p):
            for line in open(p, encoding="utf-8"):
                line = line.split("#")[0].strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    _NICK[k.strip().lower()] = v.strip()
    return _NICK


def call(p):
    """What the narrator calls a player: nickname if set, else full name."""
    return nicknames().get(p["name"].lower(), p["name"])


def call_last(p):
    return nicknames().get(p["name"].lower(), p["last"])


def words(n):
    """Spell a number for the narrator (more reliable than digits)."""
    n = int(n)
    if n < 20: return ONES[n]
    if n < 100: return TENS[n // 10] + ("" if n % 10 == 0 else "-" + ONES[n % 10])
    if n < 1000:
        r = n % 100
        return ONES[n // 100] + " " + ("hundred" if r == 0 else words(r) if r >= 10 else "oh-" + ONES[r])
    return str(n)


SPOKEN = {"76ers": "Sixers"}


def nick(t):
    return t["name"]


def spoken(t):
    return SPOKEN.get(t["name"], t["name"])


def per_name(t):
    """'the Spurs' style for the narrator."""
    return "the " + spoken(t)


def The(t):
    return "The " + spoken(t)


def top(players, key="pts"):
    return max(players, key=lambda p: (p[key], p["pts"])) if players else None


def is_td(p):
    return sum(1 for k in ("pts", "reb", "ast", "stl", "blk") if p[k] >= 10) >= 3


def chips(p):
    c = [f'{p["fgm"]}/{p["fga"]} FG']
    if p["tpm"] >= 3: c.append(f'{p["tpm"]}/{p["tpa"]} 3PT')
    if p["reb"] >= 8: c.append(f'{p["reb"]} REB')
    if p["ast"] >= 8 and len(c) < 3: c.append(f'{p["ast"]} AST')
    if len(c) < 3 and p["fta"] >= 6: c.append(f'{p["ftm"]}/{p["fta"]} FT')
    if len(c) < 3 and abs(p["pm"]) >= 10: c.append(f'{p["pm"]:+d}')
    return c[:3]


def interest(g):
    w, l = g["winner"], g["loser"]
    best = max(p["pts"] for p in w["players"] + l["players"]) if w["players"] else 0
    margin = w["score"] - l["score"]
    s = best + max(0, 15 - margin) + 10 * g["ot"]
    if l["biggest_lead"] >= 10: s += 10
    if any(is_td(p) for p in w["players"] + l["players"]): s += 8
    return s


def game_scenes(g):
    w, l = g["winner"], g["loser"]
    key = f'{g["teams"]["away"]["tri"]}-{g["teams"]["home"]["tri"]}'
    margin = w["score"] - l["score"]
    out = []
    label = (g["label"] + ("  ·  " + g["sublabel"] if g["sublabel"] else "")).upper() or "FINAL"
    if g["ot"]:
        badge = f'{nick(w).upper()} WIN IN {"OT" if g["ot"] == 1 else str(g["ot"]) + "OT"}'
    else:
        badge = f'{nick(w).upper()} WIN BY {margin}'
    comeback = l["biggest_lead"] >= 10
    if comeback:
        say = f'{The(w)} came back from {words(l["biggest_lead"])} down to beat {per_name(l)}, {words(w["score"])} to {words(l["score"])}.'
    elif margin <= 3:
        say = f'{The(w)} edge {per_name(l)}, {words(w["score"])} to {words(l["score"])}.'
    else:
        say = f'{The(w)} beat {per_name(l)}, {words(w["score"])} to {words(l["score"])}.'
    a, h = g["teams"]["away"], g["teams"]["home"]
    out.append({"type": "score", "game": key, "clip": "bg", "clip_key": "score", "say": say,
                "sub": say_display(say), "label": label,
                "rows": [(a["tri"], nick(a).upper(), a["score"]), (h["tri"], nick(h).upper(), h["score"])],
                "winner": w["tri"], "badge": badge,
                "aq": sum(1 for x, y in zip(a["periods"], h["periods"]) if x > y),
                "hq": sum(1 for x, y in zip(a["periods"], h["periods"]) if y > x), "nq": len(a["periods"])})
    tw = top(w["players"])
    if tw:
        if is_td(tw):
            nums = "·".join(str(tw[k]) for k in ("pts", "reb", "ast"))
            say = f'{call(tw)}: a triple-double. {words(tw["pts"])}, {words(tw["reb"])} and {words(tw["ast"])}.'
            out.append(player_scene(key, tw, w, nums, "PTS · REB · AST", [f'{tw["fgm"]}/{tw["fga"]} FG'], say))
        else:
            extra = f', with {words(tw["tpm"])} threes' if tw["tpm"] >= 5 else ""
            say = f'{call(tw)}: {words(tw["pts"])} points on {words(tw["fgm"])} of {words(tw["fga"])}{extra}.'
            out.append(player_scene(key, tw, w, tw["pts"], "POINTS", chips(tw), say))
        # a second winner star (triple-double or 25+) as an extra line
        others = [p for p in w["players"] if p is not tw]
        tdw = next((p for p in others if is_td(p)), None)
        if tdw:
            say = f'And {call(tdw)} had a triple-double: {words(tdw["pts"])}, {words(tdw["reb"])} and {words(tdw["ast"])}.'
            nums = "·".join(str(tdw[k]) for k in ("pts", "reb", "ast"))
            out.append(player_scene(key, tdw, w, nums, "PTS · REB · AST", ["TRIPLE-DOUBLE"], say))
    tl = top(l["players"])
    if tl and (tl["pts"] >= 30 or (tw and tl["pts"] > tw["pts"])):
        say = f'{call(tl)} had {words(tl["pts"])} for {per_name(l)}. Not enough.'
        sc = player_scene(key, tl, l, tl["pts"], "POINTS", chips(tl), say)
        sc["stamp"] = "NOT ENOUGH."
        out.append(sc)
    # quarter swing
    if comeback and len(w["periods"]) >= 4:
        diffs = [(i, w["periods"][i] - l["periods"][i]) for i in range(len(w["periods"]))]
        qi, qd = max(diffs, key=lambda x: x[1])
        if qd >= 8:
            qn = ORD.get(qi + 1, "overtime")
            say = (f'{The(l)} led by {words(l["biggest_lead"])}. Then {per_name(w)} took the {qn} quarter, '
                   f'{words(w["periods"][qi])} to {words(l["periods"][qi])}.')
            out.append({"type": "quarters", "game": key, "clip": "bg", "clip_key": "quarters", "say": say,
                        "sub": say_display(say), "w": w["tri"], "l": l["tri"], "wname": nick(w).upper(),
                        "lname": nick(l).upper(), "wp": w["periods"], "lp": l["periods"], "hl": qi,
                        "pre": f'{nick(l).upper()} LED BY {l["biggest_lead"]}',
                        "post": f'{w["tri"]} WON THE {qn.upper() if qi < 4 else "OT"} {w["periods"][qi]}–{l["periods"][qi]}',
                        "title": f'{nick(w).upper()} {w["score"]} – {l["score"]} {nick(l).upper()}'})
    return out


def player_scene(key, p, team, number, unit, chip_list, say):
    return {"type": "player", "game": key, "clip": "panel", "clip_key": p["last"].lower(), "say": say,
            "sub": say_display(say), "name": p["name"].upper(), "team": team["tri"],
            "team_name": nick(team).upper(), "number": number, "unit": unit, "chips": chip_list}


def say_display(s):
    """Subtitle text: spelled numbers back to digits."""
    import re
    vocab = {words(n): str(n) for n in range(0, 200)}
    # longest first so 'twenty-one' beats 'twenty'
    for k in sorted(vocab, key=len, reverse=True):
        s = re.sub(rf"(?<![\w-]){re.escape(k)}(?![\w-])", vocab[k], s)
        s = re.sub(rf"(?<![\w-]){re.escape(k.capitalize())}(?![\w-])", vocab[k], s)
    return s


def build(games, tonight, date, max_games=3):
    games = sorted(games, key=interest, reverse=True)
    if not games:
        return []
    n = len(games)
    featured = games[:max_games if n > max_games + 1 else n]
    rest = games[len(featured):]
    # hook = best performance of the night
    allp = [(p, g) for g in games for side in ("winner", "loser") for p in g[side]["players"]]
    star, sg = max(allp, key=lambda x: (is_td(x[0]) * 12 + x[0]["pts"]))
    cnt = COUNT.get(n, str(n))
    say = f'{cnt} game{"s" if n > 1 else ""} last night. Here\'s what you missed.'
    sk = f'{sg["teams"]["away"]["tri"]}-{sg["teams"]["home"]["tri"]}'
    rows = [(g["winner"]["tri"], g["winner"]["score"], g["loser"]["tri"], g["loser"]["score"]) for g in games]
    scenes = [{"type": "hook", "game": sk, "clip": "bg", "clip_key": "hook", "say": say, "sub": "",
               "title": f"{n} GAME{'S' if n > 1 else ''} LAST NIGHT", "rows": rows[:10], "star_last": star["last"]}]
    for g in featured:
        gs = game_scenes(g)
        if g is sg and not any(s.get("type") == "player" and s["name"] == star["name"].upper() for s in gs):
            team = g["winner"] if star in g["winner"]["players"] else g["loser"]
            gk = f'{g["teams"]["away"]["tri"]}-{g["teams"]["home"]["tri"]}'
            if is_td(star):
                nums = "·".join(str(star[k]) for k in ("pts", "reb", "ast"))
                say = f'{call(star)}: a triple-double. {words(star["pts"])}, {words(star["reb"])} and {words(star["ast"])}.'
                sc = player_scene(gk, star, team, nums, "PTS · REB · AST", [f'{star["fgm"]}/{star["fga"]} FG'], say)
            else:
                say = f'{call(star)}: {words(star["pts"])} points on {words(star["fgm"])} of {words(star["fga"])}.'
                sc = player_scene(gk, star, team, star["pts"], "POINTS", chips(star), say)
            if team is g["loser"]:
                sc["say"] += " In a loss."; sc["sub"] = say_display(sc["say"])
            gs.insert(2 if len(gs) > 2 and gs[1].get("type") == "player" else 1, sc)
        scenes += gs
    if rest:
        rows = [(g["winner"]["tri"], g["winner"]["score"], g["loser"]["tri"], g["loser"]["score"]) for g in rest]
        names = [f'{spoken(g["winner"])} over {per_name(g["loser"])}' for g in rest[:4]]
        say = "Around the league: " + ", ".join(names) + ("." if len(rest) <= 4 else ", and more.")
        scenes.append({"type": "results", "game": None, "clip": None, "say": say, "sub": say_display(say),
                       "rows": rows[:8]})
    if tonight:
        say = f'Tonight: {words(len(tonight))} game{"s" if len(tonight) > 1 else ""}. Follow for tomorrow\'s recap.'
    else:
        say = "Follow for tomorrow's recap."
    scenes.append({"type": "outro", "game": f'{featured[0]["teams"]["away"]["tri"]}-{featured[0]["teams"]["home"]["tri"]}',
                   "clip": "bg", "clip_key": "outro", "say": say, "sub": say_display(say), "tonight": tonight[:12],
                   "more": 0})
    scenes.append({"type": "logo", "game": None, "clip": None, "say": "", "sub": ""})
    return scenes


def title_and_caption(scenes, date):
    rows = scenes[0]["rows"]
    if len(rows) <= 3:
        head = " & ".join(f"{w} {ws}-{ls} {l}" for w, ws, l, ls in rows)
    else:
        head = f"{len(rows)} games recap"
    t = f'{head} 🏀 | Nightcap ({date:%b} {date.day})'
    script = "\n".join(s["sub"] or s["say"] for s in scenes)
    return t, script
