# silence-cut

Remove the pauses from a talking-head video in one command. It works on plain
room recordings, and it has a `car` preset for the noisy phone videos many
creators shoot in a parked car, where engine and AC hum hide every pause from
normal silence detection.

It writes a cut plan you can read and edit (JSON) and, if you ask, renders the
tightened video with ffmpeg.

> **Status:** new (December 2026). Pulled out of the scripts I use to edit my
> own Arabic explainer reels. Issues and pull requests are welcome.

## Install

Needs Python 3.9+ and [ffmpeg](https://ffmpeg.org/) on your PATH.

```bash
pip install git+https://github.com/Nisaqco/silence-cut
```

## Use

```bash
# quiet room: plan + rendered video
silence-cut take.mov --render take_cut.mp4

# phone in a car: filter the hum out of the detection signal first
silence-cut take.mov --preset car --render take_cut.mp4

# drop a retake (source seconds 33.9 to 44.0), stop at the last word,
# and keep a deliberate half-second pause before the word at 61.2 s
silence-cut take.mov --drop 33.9-44.0 --end 75.87 --pause 61.2 --render take_cut.mp4
```

Output on a 5.5 s test clip with two pauses:

```
segments=3  kept=3.40s  removed=2.10s of 5.50s
     0.00 ->    1.10  ( 1.10)
     2.40 ->    3.60  ( 1.20)
     4.40 ->    5.50  ( 1.10)
plan: take.cut.json
```

## Options

| Option | Default (`room` / `car`) | What it does |
|---|---|---|
| `--preset` | `room` | Starting values for the options below |
| `--noise` | `-32dB` / `-26dB` | Anything quieter than this counts as a pause |
| `--min` | `0.25` / `0.22` | Shortest pause (seconds) worth removing |
| `--pad` | `0.10` / `0.08` | Breath kept before and after each piece of speech |
| `--minseg` | `0.25` / `0.12` | Drop speech pieces shorter than this (lower it if short words disappear) |
| `--pre` | none / `highpass=f=300,lowpass=f=6000` | ffmpeg filter used **only for detection**; the cut keeps the original audio |
| `--drop A-B` | | Remove a source range entirely (a retake, an "umm"). Repeatable |
| `--end T` | | Ignore everything after source time T |
| `--pause T` | | Keep a 0.5 s pause before the word that starts at source time T. Repeatable |
| `--json PATH` | `<input>.cut.json` | Where to write the plan |
| `--render OUT` | | Also write the cut file (H.264 + AAC, frame-accurate) |

### Tuning for noisy recordings

If `silence-cut` finds no pauses, the room is louder than `--noise`. Raise the
threshold a little at a time (`-26dB`, then `-22dB`) and keep the `--pre`
filter so the hum is removed before detection. If short words get cut, lower
`--minseg` to `0.12`.

## The cut plan

```json
{
 "source": "/path/take.mov",
 "src_dur": 83.2,
 "total": 61.4,
 "settings": {"noise": "-32dB", "min": 0.25, "pad": 0.1, "minseg": 0.25, "pre": ""},
 "keep": [[0.9, 4.31], [4.62, 9.8]]
}
```

`keep` lists the source ranges to keep, in seconds. Feed it to your own editor
or caption script, or let `--render` do the cut.

## Tests

```bash
python3 -m unittest discover -s tests
```

## العربي

أداة بتشيل السكتات من فيديو كلام قدام الكاميرا بأمر واحد. فيها إعداد `car`
للفيديوهات اللي بتتصوّر بالموبايل جوه العربية، لأن صوت المكيّف والموتور
بيخبّي السكتات عن الكشف العادي.

```bash
silence-cut take.mov --preset car --render take_cut.mp4
```

## License

MIT
