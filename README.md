# reel-clipfind

Rank the best clip windows in a long video from its transcript —
hook, emotion, value, shareability. Heuristic scoring only: the
scores come from the transcript text itself. No model, no network,
no key, no account. Pure Python, no dependencies.

You feed it a transcript (for example from Whisper) and it returns
the strongest windows to cut into Reels, Shorts, or TikToks, each
with its start and end time, a title and hook, scores, a retention
estimate, and the transcript text it is based on. Every clip cites
its transcript lines — a clip with no transcript evidence is never
returned.

## Install

Not on PyPI yet — install from GitHub:

```bash
pip install git+https://github.com/namankumarchotia-jpg/reel-clipfind.git
```

## Example

`examples/transcript.json` is a small hand-written transcript:
8 segments, 96 seconds, about index funds and saving. Run it:

```python
import json
from reel_clipfind import find_clips, score_text

transcript = json.load(open("examples/transcript.json"))
result = find_clips(transcript, count=3)

print(result["ranker"])   # heuristic
for clip in result["clips"]:
    print(clip["id"], f'{clip["start"]}-{clip["end"]}s',
          clip["scores"]["overall"], clip["title"])
# clip-01 0.0-60.0s 6.9 Stop doing this with your money.
# clip-02 60.0-84.0s 6.7 Rule number one, never invest money you need next month.
# clip-03 48.0-72.0s 6.6 Imagine you save ten thousand rupees a month for ten years.

print(score_text("Stop doing this with your money. Nobody tells you the truth."))
# {'hook': 8, 'emotion': 0, 'value': 4, 'shareability': 3}
```

`examples/transcript-cooking.json` is a second hand-written
transcript: a cooking video, 8 segments, 90 seconds. Point the same
example at it to see the ranking on different subject matter:

```python
transcript = json.load(open("examples/transcript-cooking.json"))
result = find_clips(transcript, count=3)
# clip-01 0.0-46.0s 7.6 Stop making this mistake with your pasta.
# clip-02 58.0-80.0s 6.9 Imagine your guests taking the first bite and going quiet.
# clip-03 23.0-69.0s 6.2 Here is the first step.
```

Each clip also carries `hook`, `reason`, `retention`, and
`evidence` (the transcript text of that window), and the result
carries a `debate` string that says, in plain words, how the
ranking was done.

Or from the command line, with a transcript JSON file
(see `examples/transcript.json`):

```bash
reel-clipfind examples/transcript.json --count 3
reel-clipfind examples/transcript.json --summary
reel-clipfind examples/transcript.json --min-seconds 20 --max-seconds 30 --out clips.json
```

The transcript file is `{"segments": [{"start", "end", "text"}, ...]}`.
Candidate windows use segments in start-time order, even if the input is shuffled.
Set `band_bonus=0` in `find_clips` or pass `--band-bonus 0` on the command line
to disable the default one-point preference for clips between 20 and 30 seconds.
Set `band_bonus=0` in `find_clips` or pass `--band-bonus 0` on the command line
to disable the default one-point preference for clips between 20 and 30 seconds.

## How it scores

Four scores, 0–10 each, from the words in the window:

- **Hook** — strong opening words in the first few words
  ("stop", "nobody", "secret", "truth", "mistake", "why", "how",
  "imagine", "warning", ...). Base 4, up to 10.
- **Emotion** — emotional words ("amazing", "shocking", "fear",
  "proud", "regret", "dream", ...).
- **Value** — practical-value words ("how to", "step", "tip",
  "rule", "save", "earn", "money", "learn", ...).
- **Shareability** — speaks to the viewer ("you", "we"), asks a
  question, or uses a universal claim ("never", "always",
  "everyone").

`overall` is a weighted mix (hook 0.35, emotion 0.25, value 0.20,
shareability 0.20). Windows in the 20–30 second reel band get a
+1.0 bonus. `retention` estimates how well the window holds a
viewer: hook strength in the first 3 seconds, plus a point for
ending on a complete thought. Overlapping windows are
de-duplicated: a window overlapping more than 50% with a better
window already kept is dropped.

## Who this is for

If you turn long videos into short clips — a finance creator
repurposing a 20-minute video into Reels, a podcaster cutting
Shorts, an editor finding the quotable minute in an hour-long
interview — the hard part is knowing *where* to cut. This package
is the first pass: point it at a transcript and it tells you, in
seconds, which windows are worth watching first, with the exact
words that made each one score. It is also useful inside a bigger
pipeline: feed it the transcript your transcription step produced
and hand its ranked clips, with their evidence text, to the editor
or cutting tool that does the actual work.

## Honest limits

- **Heuristic only.** The scores are word-count rules, not a
  model judging quality. A window can score high and still be a
  bad clip, and a quiet, powerful moment can score low. Watch the
  top clips before you cut.
- **No transcription included.** This package does not listen to
  audio or video. Feed it a transcript from Whisper or a similar
  tool, in the `{"segments": [...]}` format above.
- **No video cutting.** It returns start and end times; cutting
  the video is your editor's job.
- **English word lists.** The hook, emotion, and value words are
  English. Transcripts in other languages will score near the
  floor on every axis.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Good first issues are
labelled `good first issue`.

## Licence

MIT. See [LICENSE](LICENSE).
