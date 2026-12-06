"""Last night's games from ESPN's public API (used because cdn.nba.com refuses some networks).
Produces the same shapes as data.py: normalised games (with play-by-play attached) and tonight's list."""
import datetime as dt

BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
SUFFIX = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}
# ESPN's short codes -> the standard NBA ones used everywhere else
TRI = {"UTAH": "UTA", "NY": "NYK", "WSH": "WAS", "GS": "GSW", "NO": "NOP", "SA": "SAS", "PHO": "PHX", "BRK": "BKN"}


def tri(code):
    return TRI.get(code, code)


def _split(name):
    toks = name.split()
    core = [t for t in toks if t.lower() not in SUFFIX] or toks
    return (" ".join(core[:-1]), core[-1]) if len(core) > 1 else ("", core[0])


def _pair(v):
    try:
        a, b = str(v).split("-")
        return int(a), int(b)
    except Exception:
        return 0, 0


def _int(v):
    try:
        return int(str(v).replace("+", ""))
    except Exception:
        return 0


def _players(block):
    st = block["statistics"][0]
    keys = [k.lower() for k in (st.get("keys") or [])]
    names = [n.upper() for n in (st.get("names") or st.get("labels") or [])]

    def idx(key, name):
        if key.lower() in keys: return keys.index(key.lower())
        if name in names: return names.index(name)
        return None
    I = {"pts": idx("points", "PTS"), "fg": idx("fieldGoalsMade-fieldGoalsAttempted", "FG"),
         "tp": idx("threePointFieldGoalsMade-threePointFieldGoalsAttempted", "3PT"),
         "ft": idx("freeThrowsMade-freeThrowsAttempted", "FT"), "reb": idx("rebounds", "REB"),
         "ast": idx("assists", "AST"), "stl": idx("steals", "STL"), "blk": idx("blocks", "BLK"),
         "pm": idx("plusMinus", "+/-")}
    out, ids = [], {}
    for a in st.get("athletes", []):
        s = a.get("stats") or []
        if a.get("didNotPlay") or not s:
            continue
        g = lambda k: s[I[k]] if I[k] is not None and I[k] < len(s) else "0"
        name = a["athlete"].get("displayName", "")
        first, last = _split(name)
        fgm, fga = _pair(g("fg")); tpm, tpa = _pair(g("tp")); ftm, fta = _pair(g("ft"))
        p = {"first": first, "last": last, "name": name, "pts": _int(g("pts")), "reb": _int(g("reb")),
             "ast": _int(g("ast")), "stl": _int(g("stl")), "blk": _int(g("blk")), "fgm": fgm, "fga": fga,
             "tpm": tpm, "tpa": tpa, "ftm": ftm, "fta": fta, "pm": _int(g("pm"))}
        out.append(p)
        ids[str(a["athlete"].get("id"))] = name
    return out, ids


def _pbp(plays, ids):
    """ESPN plays -> the NBA-style actions scoreboard.events() reads."""
    acts = []
    for pl in plays:
        try:
            aw, hm = int(pl.get("awayScore")), int(pl.get("homeScore"))
        except (TypeError, ValueError):
            continue
        sv = pl.get("scoreValue") or 0
        made = bool(pl.get("scoringPlay")) and sv > 0
        who = ""
        parts = pl.get("participants") or []
        if parts:
            who = ids.get(str(parts[0].get("athlete", {}).get("id")), "")
        text = pl.get("text", "")
        kind = (pl.get("type") or {}).get("text", "")
        acts.append({"scoreAway": str(aw), "scoreHome": str(hm), "playerName": _split(who)[1] if who else "",
                     "actionType": {1: "freethrow", 2: "2pt", 3: "3pt"}.get(sv, "other") if made else "other",
                     "subType": "DUNK" if "dunk" in (kind + " " + text).lower() else kind,
                     "shotResult": "Made" if made else "", "description": text})
    return acts


def _biggest_leads(acts):
    lead_a = lead_h = 0
    for a in acts:
        d = int(a["scoreAway"]) - int(a["scoreHome"])
        lead_a, lead_h = max(lead_a, d), max(lead_h, -d)
    return lead_a, lead_h


def load_night(date, get):
    sb = get(f"{BASE}/scoreboard?dates={date:%Y%m%d}", f"espn_sb_{date:%Y%m%d}.json", 1)
    games = []
    for ev in sb.get("events", []):
        if not ev["status"]["type"].get("completed"):
            continue
        comp = ev["competitions"][0]
        head = ((comp.get("notes") or [{}])[0].get("headline") or "")
        label, sub = (head.split(" - ", 1) + [""])[:2] if head else ("", "")
        summ = get(f"{BASE}/summary?event={ev['id']}", f"espn_sum_{ev['id']}.json", 48)
        teams, all_ids = {}, {}
        box = {tri(b["team"]["abbreviation"]): b for b in summ.get("boxscore", {}).get("players", [])}
        for c in comp["competitors"]:
            t = c["team"]
            code = tri(t["abbreviation"])
            players, ids = _players(box[code]) if code in box else ([], {})
            all_ids.update(ids)
            teams[c["homeAway"]] = {"tri": code, "city": t.get("location", ""), "name": t.get("name") or t.get("shortDisplayName", tri),
                                    "score": int(c["score"]), "periods": [int(float(x.get("value", 0))) for x in c.get("linescores", [])],
                                    "biggest_lead": 0, "players": players}
        acts = _pbp(summ.get("plays", []), all_ids)
        la, lh = _biggest_leads(acts)
        teams["away"]["biggest_lead"], teams["home"]["biggest_lead"] = la, lh
        a, h = teams["away"], teams["home"]
        g = {"id": ev["id"], "label": label.strip(), "sublabel": sub.strip(), "teams": teams, "pbp": acts}
        g["winner"], g["loser"] = (a, h) if a["score"] > h["score"] else (h, a)
        g["ot"] = max(len(a["periods"]) - 4, 0)
        games.append(g)
    tonight = []
    try:
        nxt = date + dt.timedelta(days=1)
        sb2 = get(f"{BASE}/scoreboard?dates={nxt:%Y%m%d}", f"espn_sb_{nxt:%Y%m%d}.json", 6)
        try:
            from zoneinfo import ZoneInfo
            et = ZoneInfo("America/New_York")
        except Exception:
            et = dt.timezone(dt.timedelta(hours=-5))
        for ev in sb2.get("events", []):
            c = {x["homeAway"]: tri(x["team"]["abbreviation"]) for x in ev["competitions"][0]["competitors"]}
            t = dt.datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).astimezone(et)
            tonight.append({"away": c.get("away", ""), "home": c.get("home", ""),
                            "et": f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'} ET", "label": ""})
    except Exception:
        pass
    return games, tonight
