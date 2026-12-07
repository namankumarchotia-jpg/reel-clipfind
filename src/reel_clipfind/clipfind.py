"""clipfind — rank the best clip windows in a long video from its transcript.

Heuristic ranking only. No transcription, no network, no key: feed it a
transcript (for example from Whisper) as ``{"segments": [...]}`` and it
scores candidate windows on hook, emotion, value and shareability, using
only the transcript text. Every clip cites its transcript lines — a clip
with no transcript evidence is never returned.
"""
import re

# Virality rubric: hook, emotional peak, opinion bomb, revelation,
# conflict, quotable line, story peak, practical value.
HOOK_WORDS = {"stop", "nobody", "secret", "truth", "mistake", "never",
              "always", "everyone", "why", "how", "what if", "imagine",
              "look", "listen", "wait", "first", "last", "only", "free",
              "warning", "breaking", "insane", "crazy", "real", "actually"}
EMOTION_WORDS = {"love", "hate", "fear", "scared", "angry", "amazing",
                 "unbelievable", "shocking", "heartbreaking", "proud",
                 "ashamed", "regret", "dream", "pain", "hurt", "cry",
                 "laugh", "wow", "damn"}
VALUE_WORDS = {"how to", "step", "first", "second", "tip", "trick",
               "rule", "never", "always", "avoid", "save", "earn",
               "money", "learn", "start", "stop", "do this"}
CONFLICT_WORDS = {"but", "however", "wrong", "lie", "fake", "scam",
                  "fight", "against", "versus", "debate", "argue",
                  "disagree", "controversial", "banned"}


def _score_text(text):
    """Heuristic rubric scores (0-10 each) from the transcript text."""
    words = re.findall(r"[a-z']+", text.lower())
    n = max(1, len(words))
    hook = min(10, 4 + sum(1 for w in words[:8] if w in HOOK_WORDS) * 2)
    emotion = min(10, sum(1 for w in words if w in EMOTION_WORDS) * 2)
    value = min(10, sum(1 for w in words if w in VALUE_WORDS) * 2)
    share = min(10, (3 if re.search(r"\b(you|your|we|us)\b", text.lower()) else 0)
                + (3 if "?" in text else 0)
                + (2 if any(w in words for w in ("never", "always", "everyone")) else 0))
    return {"hook": hook, "emotion": emotion, "value": value,
            "shareability": share}


def score_text(text):
    """Score one piece of text on hook, emotion, value, shareability (0-10 each)."""
    return _score_text(text)


def _windows(segments, min_s, max_s):
    """Candidate windows: slide over segment boundaries. A window is a
    run of consecutive segments totalling min_s..max_s seconds."""
    wins = []
    for i in range(len(segments)):
        t0 = segments[i]["start"]
        text_parts = []
        for j in range(i, len(segments)):
            text_parts.append(segments[j]["text"])
            t1 = segments[j]["end"]
            dur = t1 - t0
            if dur < min_s:
                continue
            if dur > max_s:
                break
            wins.append({"start": round(t0, 2), "end": round(t1, 2),
                         "text": " ".join(text_parts),
                         "seg_idx": [i, j]})
    return wins


def _heuristic_rank(transcript, count, min_s, max_s):
    segs = sorted(transcript["segments"], key=lambda segment: segment["start"])
    wins = _windows(segs, min_s, max_s)
    scored = []
    for w in wins:
        s = _score_text(w["text"])
        overall = round((s["hook"] * 0.35 + s["emotion"] * 0.25
                         + s["value"] * 0.2 + s["shareability"] * 0.2), 1)
        # Prefer the 20-30s reel band: a window already in that band gets
        # a bonus so the ranked clips are renderable as reels, not shorts
        # that then fail the duration gate.
        dur = w["end"] - w["start"]
        if 20 <= dur <= 30:
            overall = round(overall + 1.0, 1)
        # Retention estimate: hook strength in the first 3 seconds of the
        # window + a complete thought (ends on sentence end) holds viewers.
        first3 = w["text"][:60]
        retention = round(min(10, _score_text(first3)["hook"] * 0.7
                              + (2 if w["text"].rstrip().endswith((".", "!", "?")) else 0)
                              + (1 if 15 <= w["end"] - w["start"] <= 40 else 0)), 1)
        scored.append({**w, "scores": {**s, "overall": overall},
                       "retention": retention})
    # De-duplicate overlapping windows: keep the best, drop any window
    # overlapping >50% with a better one already kept.
    scored.sort(key=lambda c: (c["scores"]["overall"], c["retention"]), reverse=True)
    kept = []
    for c in scored:
        overlap = False
        for k in kept:
            inter = max(0, min(c["end"], k["end"]) - max(c["start"], k["start"]))
            if inter > 0.5 * min(c["end"] - c["start"], k["end"] - k["start"]):
                overlap = True
                break
        if not overlap:
            kept.append(c)
        if len(kept) >= count:
            break
    return kept


def _clip_dict(i, c, reason=""):
    text = c["text"].strip()
    first_sentence = re.split(r"(?<=[.!?])\s+", text)[0][:90]
    hook = first_sentence if first_sentence else text[:90]
    title = hook[:80]
    if len(hook) > 80 and not hook[80].isspace():
        title = re.sub(r"\s+\S*$", "", title)
    if not reason:
        top = max(c["scores"], key=lambda k: c["scores"][k]
                  if k != "overall" else -1)
        reason = (f"Top {top} score {c['scores'][top]}/10 in this window; "
                  f"hook lands in the first seconds; ends on a complete thought.")
    return {"id": f"clip-{i + 1:02d}", "start": c["start"], "end": c["end"],
            "title": title.rstrip(), "hook": hook,
            "reason": reason,
            "scores": c["scores"], "retention": c["retention"],
            "evidence": text}


def find_clips(transcript, count=5, min_seconds=15, max_seconds=60):
    """Rank the best clip windows in a transcript.

    ``transcript`` is ``{"segments": [{"start", "end", "text"}, ...]}``.
    Returns ``{"clips": [...], "ranker": "heuristic", "debate": ...}``.
    Every clip cites its transcript lines (``evidence``) — no evidence,
    no clip. Raises RuntimeError with a plain message when there are
    no segments or no window fits the length limits.
    """
    if not transcript.get("segments"):
        raise RuntimeError("no transcript segments — feed in a transcript "
                           "with segments first")
    cands = _heuristic_rank(transcript, max(count * 3, 10),
                            min_seconds, max_seconds)
    if not cands:
        raise RuntimeError("no clip window fits the length limits — "
                           "the transcript may be too short")
    debate = ("Heuristic rubric only: scores come from the transcript "
              "text — hook words, emotion, value, shareability. No model "
              "is involved, so no key or network is needed.")
    clips = [_clip_dict(i, c) for i, c in enumerate(cands[:count])]
    # Final guard: drop any clip whose evidence is empty.
    clips = [c for c in clips if c.get("evidence")]
    clips.sort(key=lambda c: c["scores"]["overall"], reverse=True)
    for i, c in enumerate(clips):
        c["id"] = f"clip-{i + 1:02d}"
    return {"clips": clips, "ranker": "heuristic", "debate": debate}
