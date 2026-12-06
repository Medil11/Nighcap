<p align="center"><img src="logo.svg" width="72" alt="Nightcap logo: a crescent moon drawn as a basketball"></p>

<h1 align="center">Nightcap</h1>

<p align="center"><b>Last night's NBA games, as a 60-second vertical recap made automatically every morning.</b><br>
Scores, the night's stars, comebacks and the plays you missed: narrated, and cut to the right clips.</p>

<p align="center"><img src="demo.gif" width="270" alt="Demo: final scores, a game card, a player card and the animated Nightcap logo"></p>
<p align="center"><sub>Demo from Dec 5, 2026, graphics only. In real use, each card also shows that player's own basket from your screen recording.</sub></p>

Personal project: an end-to-end pipeline from public sports data to a finished video (ingestion, story selection, text-to-speech, OCR-driven clip matching, rendering).

## What it does

1. **Data**: last night's finals, box scores and play-by-play from ESPN's public API (NBA.com feed as fallback).
2. **Story**: ranks the games (close finishes, comebacks, triple-doubles, 30-point games, big nights in a loss) and writes the script.
3. **Voice**: offline narration with [Kokoro](https://github.com/thewh1teagle/kokoro-onnx), with a pronunciation and nickname list.
4. **Clips**: reads the score bug in your screen recording with OCR (RapidOCR) a few times per second, matches every change of score to the play-by-play, and so knows *who* scored *what* and *when*. Each player card gets that player's own basket (dunks first, then threes). A single nightly-recap recording is split by game the same way.
5. **Render**: draws every frame (Pillow) in the Nightcap look and encodes with FFmpeg, plus a background beat generated in code.

## Run it

Needs Python 3.11+ and FFmpeg (`winget install Gyan.FFmpeg` on Windows).

```bash
pip install -r requirements.txt
python nba_recap.py --date 2026-12-04 --sample sample --no-clips   # offline demo
```

Every morning:

```bash
python nba_recap.py --morning
```

It opens the NBA's *Nightly Recap* on YouTube, waits for your screen recording (Win + Alt + R) to land in `Videos\Captures`, then makes the video in `output/` with a `.txt` (title, script, clips used) and opens it.

Other options: `--date YYYY-MM-DD`, `--no-clips`, `--voice am_adam`, `--max-games 2`, `--recordings <folder>`.

To schedule it daily on Windows:

```powershell
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
$act = New-ScheduledTaskAction -Execute $py -Argument "nba_recap.py --morning" -WorkingDirectory "<this folder>"
Register-ScheduledTask -TaskName "Nightcap" -Action $act -Trigger (New-ScheduledTaskTrigger -Daily -At 9:00am)
```

### Fixing a clip, a name or a pronunciation

- `recordings/<date>/clips.txt`: `SAS-DAL  flagg  3:26` puts that play on Flagg's card.
- `nicknames.txt`: `Victor Wembanyama=Wemby`.
- `pronunciations.txt`: `Celtics=Seltics`.

## Look

Fight-poster style borrowed from [Undercard](https://github.com/Medil11/Undercard): black ground, poster-white Anton caps, one moon-yellow band, square corners, scores on a centre axis with one block per quarter won. Brand name and handle: `BRAND` and `HANDLE` at the top of `graphics.py`.

## Layout

```
nba_recap.py   command line, morning routine, rendering pipeline
espn.py        ESPN data → games, box scores, play-by-play
data.py        data loading, NBA.com fallback
story.py       picks the stories and writes the script
voice.py       Kokoro narration
scoreboard.py  OCR of the score bug, game splitting, play matching
clips.py       chooses the clip for each scene
graphics.py    the Nightcap look, frame by frame
audio.py       beat and mix
sample/        one night of data for the offline demo
```

## Data, footage and licences

Game data belongs to ESPN / the NBA and is used under their terms. **No footage is included or downloaded**: clips come from your own screen recordings, which stay on your machine (`recordings/` is git-ignored). Keep clips short and check each platform's rules before posting.

Code under the MIT licence. Fonts (Anton, Archivo, Unbounded) under the SIL Open Font License, see `fonts/`.
