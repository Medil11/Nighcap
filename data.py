"""Fetch last night's NBA games from the NBA's public JSON feeds (cdn.nba.com)."""
import json, os, shutil, subprocess, datetime as dt, urllib.request, urllib.error

SCHEDULE_URLS = ["https://cdn.nba.com/static/json/staticData/scheduleLeagueV2_1.json",
                 "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"]
SCOREBOARD_URL = "https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json"
PBP_URL = "https://cdn.nba.com/static/json/liveData/playbyplay/playbyplay_{gid}.json"
BOX_URL = "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{gid}.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://www.nba.com",
    "Referer": "https://www.nba.com/",
    "Cache-Control": "no-cache",
}
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")


def _get(url, cache_name=None, max_age_h=6):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, cache_name) if cache_name else None
    if path and os.path.exists(path):
        age_h = (dt.datetime.now().timestamp() - os.path.getmtime(path)) / 3600
        if age_h < max_age_h:
            return json.load(open(path, encoding="utf-8"))
    data = None
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        first = e
        # the NBA's CDN sometimes refuses Python itself: ask again with Windows' built-in curl
        curl = shutil.which("curl.exe") or shutil.which("curl")
        if not curl:
            raise
        cmd = [curl, "-s", "-f", "-L", "--compressed", "--max-time", "40", url]
        for k, v in HEADERS.items():
            cmd += ["-H", f"{k}: {v}"]
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode != 0 or not r.stdout:
            raise RuntimeError(f"{url} refused ({first}; curl exit {r.returncode})")
        data = json.loads(r.stdout.decode("utf-8"))
    if path:
        json.dump(data, open(path, "w", encoding="utf-8"))
    return data


def _games_on(schedule, date):
    """date: datetime.date (US Eastern game date)."""
    want = date.strftime("%m/%d/%Y")
    for gd in schedule["leagueSchedule"]["gameDates"]:
        if gd["gameDate"].startswith(want):
            return gd["games"]
    return []


def team_of(t):
    return {"tri": t["teamTricode"], "city": t.get("teamCity", ""), "name": t.get("teamName", t["teamTricode"])}


def load_night(date, sample_dir=None):
    """Return (games, tonight). games: list of normalised final games; tonight: list of next-day games."""
    if sample_dir:
        schedule = json.load(open(os.path.join(sample_dir, "schedule.json"), encoding="utf-8"))
    else:
        try:
            import espn
            games, tonight = espn.load_night(date, lambda u, n, h: _get(u, n, max_age_h=h))
            print("  (data: ESPN)")
            return games, tonight
        except SystemExit:
            raise
        except Exception as e:
            print(f"  ESPN data failed ({e}), trying NBA.com…")
        schedule, errs = None, []
        for u in SCHEDULE_URLS:
            try:
                schedule = _get(u, "schedule.json", max_age_h=12)
                break
            except Exception as e:
                errs.append(str(e))
        if schedule is None:
            schedule = scoreboard_as_schedule(date, errs)
    games = []
    for g in _games_on(schedule, date):
        gid = g["gameId"]
        if sample_dir:
            p = os.path.join(sample_dir, f"boxscore_{gid}.json")
            if not os.path.exists(p):
                continue
            box = json.load(open(p, encoding="utf-8"))
        else:
            try:
                box = _get(BOX_URL.format(gid=gid), f"box_{gid}.json", max_age_h=48)
            except Exception as e:
                print(f"  ! no box score for {gid}: {e}")
                continue
        gm = box["game"]
        if gm.get("gameStatus") != 3:
            continue  # not final
        games.append(normalise(gm, g))
    tonight = []
    for g in _games_on(schedule, date + dt.timedelta(days=1)):
        t_utc = g.get("gameDateTimeUTC") or g.get("gameTimeUTC")
        et = None
        if g.get("gameDateTimeEst"):
            et = dt.datetime.fromisoformat(g["gameDateTimeEst"].replace("Z", ""))
        tonight.append({"away": g["awayTeam"]["teamTricode"], "home": g["homeTeam"]["teamTricode"],
                        "et": f"{et.hour % 12 or 12}:{et.minute:02d} {'AM' if et.hour < 12 else 'PM'} ET" if et else "",
                        "label": g.get("gameLabel", "")})
    return games, tonight


def _player(p):
    s = p.get("statistics", {})
    return {
        "first": p.get("firstName", ""), "last": p.get("familyName", p.get("name", "")),
        "name": p.get("name") or f'{p.get("firstName","")} {p.get("familyName","")}'.strip(),
        "pts": s.get("points", 0), "reb": s.get("reboundsTotal", 0), "ast": s.get("assists", 0),
        "stl": s.get("steals", 0), "blk": s.get("blocks", 0),
        "fgm": s.get("fieldGoalsMade", 0), "fga": s.get("fieldGoalsAttempted", 0),
        "tpm": s.get("threePointersMade", 0), "tpa": s.get("threePointersAttempted", 0),
        "ftm": s.get("freeThrowsMade", 0), "fta": s.get("freeThrowsAttempted", 0),
        "pm": int(s.get("plusMinusPoints", 0) or 0),
    }


def normalise(gm, sched_game):
    out = {"id": gm["gameId"], "label": sched_game.get("gameLabel", "") or "",
           "sublabel": sched_game.get("gameSubLabel", "") or "", "teams": {}}
    for side in ("awayTeam", "homeTeam"):
        t = gm[side]
        tm = team_of(t)
        tm["score"] = int(t["score"])
        tm["periods"] = [int(p["score"]) for p in t.get("periods", [])]
        tm["biggest_lead"] = int(t.get("statistics", {}).get("biggestLead", 0) or 0)
        tm["players"] = [_player(p) for p in t.get("players", []) if p.get("played", "1") == "1"]
        out["teams"]["away" if side == "awayTeam" else "home"] = tm
    a, h = out["teams"]["away"], out["teams"]["home"]
    out["winner"], out["loser"] = (a, h) if a["score"] > h["score"] else (h, a)
    out["ot"] = max(len(a["periods"]) - 4, 0)
    return out


def load_pbp(gid, sample_dir=None):
    """Play-by-play actions of a game (who scored, when, what kind of shot)."""
    if sample_dir:
        p = os.path.join(sample_dir, f"playbyplay_{gid}.json")
        return json.load(open(p, encoding="utf-8"))["game"]["actions"] if os.path.exists(p) else []
    try:
        return _get(PBP_URL.format(gid=gid), f"pbp_{gid}.json", max_age_h=48)["game"]["actions"]
    except Exception as e:
        print(f"  ! no play-by-play for {gid}: {e}")
        return []


def scoreboard_as_schedule(date, errs):
    """Fallback when the season schedule is refused: the live scoreboard (it keeps last night's games
    until around noon US Eastern, i.e. early evening in France)."""
    try:
        sb = _get(SCOREBOARD_URL, "scoreboard.json", max_age_h=0)["scoreboard"]
    except Exception as e:
        raise SystemExit("Couldn't reach the NBA data feed:\n  " + "\n  ".join(errs + [str(e)]) +
                         "\nCheck your internet connection, then try again in a few minutes.")
    if sb.get("gameDate") != date.isoformat():
        raise SystemExit(f"The NBA schedule is refused and the live scoreboard is already on {sb.get('gameDate')}. "
                         "Run it again later, or send me the error.")
    games = [{"gameId": g["gameId"], "gameLabel": g.get("gameLabel", ""), "gameSubLabel": g.get("gameSubLabel", ""),
              "awayTeam": {"teamTricode": g["awayTeam"]["teamTricode"]},
              "homeTeam": {"teamTricode": g["homeTeam"]["teamTricode"]}} for g in sb.get("games", [])]
    print("  (season schedule refused: using the live scoreboard instead)")
    return {"leagueSchedule": {"gameDates": [{"gameDate": date.strftime("%m/%d/%Y") + " 00:00:00", "games": games}]}}
