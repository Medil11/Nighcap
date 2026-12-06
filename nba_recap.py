"""NBA Last Night — automatic daily recap video.

    python nba_recap.py                    # last night's games, clips from recordings/<date>/
    python nba_recap.py --date 2026-12-04  # a specific night (US date)
    python nba_recap.py --youtube          # open the official highlights to record, then stop
    python nba_recap.py --no-clips         # graphics + voice only
"""
import argparse, datetime as dt, os, shutil, subprocess, sys, json, webbrowser, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import data, story, graphics, clips, audio  # noqa: E402

FPS = 30
MIN = {"hook": 3.4, "score": 3.0, "player": 3.6, "quarters": 4.6, "results": 3.0, "outro": 3.2, "logo": 3.0}


def last_night():
    try:
        from zoneinfo import ZoneInfo
        now = dt.datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        now = dt.datetime.utcnow() - dt.timedelta(hours=5)
    return (now - dt.timedelta(days=1)).date()


def check_ffmpeg():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        sys.exit("ffmpeg not found. On Windows: winget install Gyan.FFmpeg  (then open a new terminal)")


def open_youtube(games, date):
    for g in games:
        a, h = g["teams"]["away"], g["teams"]["home"]
        q = f'{a["name"]} vs {h["name"]} highlights {date:%B} {date.day} {date.year}'
        webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote(q))
        print(f"  opened: {q}")


def clip_reader(sc):
    """Yields footage frames for a scene (or None forever)."""
    if not sc.get("src"):
        while True: yield None
    if sc["clip"] == "panel":
        vf, size = f"scale={graphics.PW}:{graphics.PH}", (graphics.PW, graphics.PH)
    else:
        vf, size = "crop=ih*0.8*9/16:ih*0.8:(iw-ih*0.8*9/16)/2:0,scale=1080:1920,boxblur=6:1,eq=brightness=-0.12", (1080, 1920)
    from PIL import Image
    p = subprocess.Popen(["ffmpeg", "-loglevel", "quiet", "-ss", str(sc["start"]), "-t", str(sc["dur"] + 0.3),
                          "-i", sc["src"], "-vf", vf + ",fps=30", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdout=subprocess.PIPE)
    n, last = size[0] * size[1] * 3, None
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) == n:
                last = Image.frombytes("RGB", size, b)
            yield last
    finally:
        p.kill()


def render(scenes, work, out_path, date_label):
    total = sum(s["dur"] for s in scenes)
    files, start = [], 0.0
    for i, sc in enumerate(scenes):
        tmp, fin = os.path.join(work, f"s{i:02d}.tmp.mp4"), os.path.join(work, f"s{i:02d}.mp4")
        n = round(sc["dur"] * FPS)
        print(f"  scene {i+1}/{len(scenes)}: {sc['type']} ({sc['dur']:.1f}s)" + (" + clip" if sc.get("src") else ""))
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                              "-s", "1080x1920", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18",
                              "-preset", "veryfast", "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        rd = clip_reader(sc)
        for k in range(n):
            t = k / FPS
            p.stdin.write(graphics.frame(sc, t, start + t, total, date_label, next(rd), first=(i == 0)).tobytes())
        p.stdin.close()
        if p.wait() != 0:
            sys.exit("ffmpeg failed while rendering")
        os.replace(tmp, fin)
        files.append(fin)
        start += sc["dur"]
    lst = os.path.join(work, "list.txt")
    with open(lst, "w") as f:
        for fn in files:
            f.write(f"file '{os.path.basename(fn)}'\n")
    vid = os.path.join(work, "video.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", vid], check=True)
    mix = os.path.join(work, "mix.wav")
    audio.build([s["dur"] for s in scenes], mix, voice_dir=work)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", mix, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out_path], check=True)


def captures_dirs(a):
    if a.captures:
        return [a.captures]
    home = os.path.expanduser("~")
    return [d for d in (os.path.join(home, "Videos", "Captures"), os.path.join(home, "OneDrive", "Videos", "Captures"),
                        os.path.join(home, "OneDrive", "Vidéos", "Captures")) if os.path.isdir(d)]


def morning(a, date, games):
    """Open the nightly recap, wait for the recording, make the video, open it."""
    import time
    rec = a.recordings or os.path.join(HERE, "recordings", date.isoformat())
    os.makedirs(rec, exist_ok=True)
    q = f"NBA's Nightly Recap {date:%B} {date.day}, {date.year}"
    webbrowser.open("https://www.youtube.com/@NBA/search?query=" + urllib.parse.quote(q))
    print(f"\nOpened the NBA channel: {q}")
    print("Play it full screen and record with Win + Alt + R (press again to stop).")
    print("Leave this window open: the video is made as soon as your recording is saved.\n")
    start = time.time()
    caps = captures_dirs(a)
    seen = {}
    while time.time() - start < 6 * 3600:
        found = None
        for d in caps + [rec]:
            for f in os.listdir(d):
                p = os.path.join(d, f)
                if not f.lower().endswith(clips.VIDEO_EXT) or os.path.getmtime(p) < start - 60:
                    continue
                size = os.path.getsize(p)
                if seen.get(p) == size and size > 5_000_000:
                    found = p
                    break
                seen[p] = size
            if found: break
        if found:
            dest = os.path.join(rec, f"nightly_recap_{date.isoformat()}" + os.path.splitext(found)[1])
            if os.path.dirname(found) != rec:
                shutil.move(found, dest)
                found = dest
            print(f"Recording found: {os.path.basename(found)} — making the video…")
            sys.argv = [sys.argv[0], "--date", date.isoformat(), "--recordings", rec, "--voice", a.voice, "--out", a.out]
            main()
            out = os.path.join(a.out, f"NBA Last Night {date.isoformat()}.mp4")
            if os.path.exists(out) and os.name == "nt":
                os.startfile(out)
                os.startfile(os.path.join(a.out, f"NBA Last Night {date.isoformat()}.txt"))
            return
        time.sleep(20)
    print("No recording after 6 hours: making the graphics-only version.")
    sys.argv = [sys.argv[0], "--date", date.isoformat(), "--no-clips"]
    main()


def main():
    ap = argparse.ArgumentParser(description="Make the NBA Last Night recap video.")
    ap.add_argument("--date", help="US game date YYYY-MM-DD (default: last night)")
    ap.add_argument("--recordings", help="folder with your screen recordings (default: recordings/<date>)")
    ap.add_argument("--youtube", action="store_true", help="open the official highlights on YouTube and stop")
    ap.add_argument("--morning", action="store_true",
                    help="open the NBA's Nightly Recap, wait for your screen recording, then make and open the video")
    ap.add_argument("--captures", help="where Win+Alt+R saves recordings (default: Videos\\Captures)")
    ap.add_argument("--no-clips", action="store_true")
    ap.add_argument("--voice", default="am_michael", help="Kokoro voice, e.g. am_michael, am_adam, bm_george")
    ap.add_argument("--max-games", type=int, default=3, help="games covered in full when the night is busy")
    ap.add_argument("--sample", help=argparse.SUPPRESS)
    ap.add_argument("--out", default=os.path.join(HERE, "output"))
    a = ap.parse_args()

    check_ffmpeg()
    date = dt.date.fromisoformat(a.date) if a.date else last_night()
    print(f"NBA Last Night — {date:%A %d %B %Y}")
    games, tonight = data.load_night(date, a.sample)
    if not games:
        sys.exit("No finished games found for that date.")
    print(f"  {len(games)} game(s): " + ", ".join(f'{g["winner"]["tri"]} {g["winner"]["score"]}-{g["loser"]["score"]} {g["loser"]["tri"]}' for g in games))
    if a.morning:
        return morning(a, date, games)
    if a.youtube:
        open_youtube(sorted(games, key=story.interest, reverse=True)[:a.max_games], date)
        rec = a.recordings or os.path.join(HERE, "recordings", date.isoformat())
        os.makedirs(rec, exist_ok=True)
        print(f"\nRecord them, save the files into:\n  {rec}\nName each file after the teams, e.g. spurs_mavs.mp4, then run again without --youtube.")
        return

    scenes = story.build(games, tonight, date, a.max_games)
    work = os.path.join(HERE, "cache", f"work_{date.isoformat()}")
    os.makedirs(work, exist_ok=True)
    print("  voicing the script…")
    from voice import speak_all
    lens = speak_all([s["say"] for s in scenes], work, voice=a.voice)
    for s, l in zip(scenes, lens):
        mn = MIN[s["type"]] + (0.12 * len(s.get("rows", [])) if s["type"] == "results" else 0)
        s["dur"] = round(max(mn, l + 0.55) * FPS) / FPS
    found = {}
    if not a.no_clips:
        rec = a.recordings or os.path.join(HERE, "recordings", date.isoformat())
        found = clips.assign(scenes, rec, games, os.path.join(HERE, "cache"), a.sample)
        if found:
            print("  footage: " + ", ".join(f"{k} ← {os.path.basename(v)}" for k, v in found.items()))
        else:
            print(f"  no recordings in {rec} — making the graphics-only version")
    os.makedirs(a.out, exist_ok=True)
    date_label = f"{date:%b} {date.day}".upper()
    out_path = os.path.join(a.out, f"NBA Last Night {date.isoformat()}.mp4")
    render(scenes, work, out_path, date_label)
    title, script = story.title_and_caption(scenes, date)
    with open(os.path.join(a.out, f"NBA Last Night {date.isoformat()}.txt"), "w", encoding="utf-8") as f:
        f.write(f"TITLE\n{title}\n\nSCRIPT\n{script}\n\nCLIPS USED\n")
        for s in scenes:
            if s.get("src"):
                m, sec = divmod(s["start"], 60)
                how = s.get("how", "")
                note = f"  ({how})"
                f.write(f'{s["game"]:8} {s.get("clip_key",""):12} {int(m)}:{sec:04.1f}  {os.path.basename(s["src"])}{note}\n')
        for s in scenes:
            if s.get("clip") == "panel" and not s.get("src") and found:
                f.write(f'{s["game"]:8} {s.get("clip_key",""):12} no clip: none of his baskets are in your recording (add one in clips.txt)\n')
        f.write("\nTo change a clip, add a line to clips.txt in the recordings folder, e.g.\nSAS-DAL  flagg  3:26\n")
    print(f"\nDone: {out_path}\nTitle: {title}")


if __name__ == "__main__":
    main()
