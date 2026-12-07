import json
import subprocess
import sys
from pathlib import Path

import pytest

from reel_clipfind import find_clips, score_text
from reel_clipfind.__main__ import main
from reel_clipfind.clipfind import _heuristic_rank, _windows

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "transcript.json"
COOKING_EXAMPLE = ROOT / "examples" / "transcript-cooking.json"


def segs(*pairs):
    """Build a transcript from (duration, text) pairs, back to back."""
    out, t = [], 0.0
    for dur, text in pairs:
        out.append({"start": t, "end": round(t + dur, 2), "text": text})
        t += dur
    return {"segments": out}


# --- score_text ---

def test_score_text_hook_words_raise_hook():
    s = score_text("Stop doing this. Nobody tells you the truth.")
    assert s["hook"] >= 8


def test_score_text_plain_text_hook_stays_at_base():
    assert score_text("The cat sat on the mat all afternoon.")["hook"] == 4


def test_score_text_emotion_words_raise_emotion():
    s = score_text("It was amazing and shocking, I was so proud and scared.")
    assert s["emotion"] >= 8


def test_score_text_value_words_raise_value():
    s = score_text("First step, save money, learn how to earn and avoid mistakes.")
    assert s["value"] >= 6


def test_score_text_shareability_for_you_and_question():
    s = score_text("Do you want to save money? Here is what you should do.")
    assert s["shareability"] >= 6


def test_score_text_scores_capped_at_ten():
    s = score_text("stop stop stop secret truth mistake never always everyone why how")
    assert all(0 <= v <= 10 for v in s.values())


# --- windows ---

def test_windows_respect_min_and_max():
    t = segs((10, "one"), (10, "two"), (10, "three"), (10, "four"))
    wins = _windows(t["segments"], 15, 30)
    assert wins
    assert all(15 <= w["end"] - w["start"] <= 30 for w in wins)
    assert any(w["start"] == 0 and w["end"] == 20 for w in wins)


def test_windows_skip_too_short_runs():
    t = segs((5, "short"))
    assert _windows(t["segments"], 15, 60) == []


def test_reel_band_bonus_adds_one_point():
    text = "Stop, here is the secret. Learn how to save money, first step."
    in_band = segs((12, text), (12, text))
    out_band = segs((18, text), (18, text))
    a = _heuristic_rank(in_band, 1, 15, 60)[0]["scores"]["overall"]
    b = _heuristic_rank(out_band, 1, 15, 60)[0]["scores"]["overall"]
    assert a == pytest.approx(b + 1.0)


# --- find_clips ---

def test_find_clips_can_turn_off_the_reel_band_bonus():
    transcript = segs((24, "Stop and listen."))
    default = find_clips(transcript)["clips"][0]["scores"]["overall"]
    disabled = find_clips(transcript, band_bonus=0)["clips"][0]["scores"]["overall"]
    assert default == pytest.approx(disabled + 1.0)


def test_find_clips_returns_ranker_and_debate():
    r = find_clips(json.loads(EXAMPLE.read_text()))
    assert r["ranker"] == "heuristic"
    assert r["debate"]


def test_find_clips_sorted_by_overall_descending():
    r = find_clips(json.loads(EXAMPLE.read_text()), count=3)
    overalls = [c["scores"]["overall"] for c in r["clips"]]
    assert overalls == sorted(overalls, reverse=True)


def test_find_clips_have_all_fields_and_evidence():
    r = find_clips(json.loads(EXAMPLE.read_text()), count=3)
    for c in r["clips"]:
        assert {"id", "start", "end", "title", "hook", "reason",
                "scores", "retention", "evidence"} <= set(c)
        assert c["evidence"]  # every clip cites transcript text
        assert c["start"] < c["end"]
        assert 0 <= c["retention"] <= 10


def test_find_clips_count_respected():
    r = find_clips(json.loads(EXAMPLE.read_text()), count=2)
    assert len(r["clips"]) == 2


def test_find_clips_no_overlap_over_half():
    r = find_clips(json.loads(EXAMPLE.read_text()), count=5)
    clips = r["clips"]
    for i in range(len(clips)):
        for j in range(i + 1, len(clips)):
            a, b = clips[i], clips[j]
            inter = max(0, min(a["end"], b["end"]) - max(a["start"], b["start"]))
            shorter = min(a["end"] - a["start"], b["end"] - b["start"])
            assert inter <= 0.5 * shorter


@pytest.mark.parametrize("order", [(0, 1, 2), (2, 0, 1), (1, 0, 2)])
def test_find_clips_orders_segments_without_mutating_input(order):
    ordered = segs((10, "Opening line."), (10, "Middle line."),
                   (10, "Closing line."))
    segments = [ordered["segments"][i] for i in order]
    original = [dict(segment) for segment in segments]

    result = find_clips({"segments": segments}, min_seconds=30, max_seconds=30)

    assert result == find_clips(ordered, min_seconds=30, max_seconds=30)
    assert result["clips"][0]["evidence"] == "Opening line. Middle line. Closing line."
    assert segments == original


def test_find_clips_empty_segments_raises():
    with pytest.raises(RuntimeError, match="no transcript segments"):
        find_clips({"segments": []})


def test_find_clips_too_short_transcript_raises():
    with pytest.raises(RuntimeError, match="no clip window fits"):
        find_clips(segs((5, "too short to be a clip")))


def test_find_clips_ids_are_sequential():
    r = find_clips(json.loads(EXAMPLE.read_text()), count=3)
    assert [c["id"] for c in r["clips"]] == ["clip-01", "clip-02", "clip-03"]


def test_cooking_example_ranks_at_least_one_clip():
    """The second hand-written example (cooking, 8 segments, 90s)
    also ranks clips — same guarantee as the first one."""
    transcript = json.loads(COOKING_EXAMPLE.read_text())
    assert 6 <= len(transcript["segments"]) <= 8
    r = find_clips(transcript, count=3)
    assert r["clips"]
    overalls = [c["scores"]["overall"] for c in r["clips"]]
    assert overalls == sorted(overalls, reverse=True)
    assert all(c["evidence"] for c in r["clips"])


# --- CLI ---

def test_cli_passes_through_the_band_bonus(capsys):
    assert main([str(EXAMPLE), "--band-bonus", "0"]) == 0
    actual = json.loads(capsys.readouterr().out)
    expected = find_clips(json.loads(EXAMPLE.read_text(encoding="utf-8")), band_bonus=0)
    assert actual == expected


def test_cli_end_to_end_on_example(tmp_path, capsys):
    rc = main([str(EXAMPLE)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ranker"] == "heuristic"
    assert len(out["clips"]) >= 1
    assert all(c["evidence"] for c in out["clips"])


def test_cli_summary(tmp_path, capsys):
    rc = main([str(EXAMPLE), "--summary", "--count", "2"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "clip-01" in out and "clip-02" in out
    assert "overall" in out


def test_cli_out_writes_file(tmp_path):
    out_path = tmp_path / "clips.json"
    rc = main([str(EXAMPLE), "--count", "2", "--out", str(out_path)])
    assert rc == 0
    data = json.loads(out_path.read_text())
    assert len(data["clips"]) == 2


def test_cli_missing_file_nonzero(capsys):
    rc = main(["/does/not/exist.json"])
    assert rc != 0
    assert "not found" in capsys.readouterr().err


def test_cli_empty_segments_nonzero(tmp_path, capsys):
    bad = tmp_path / "empty.json"
    bad.write_text(json.dumps({"segments": []}))
    rc = main([str(bad)])
    assert rc != 0
    assert "no transcript segments" in capsys.readouterr().err


def test_cli_via_console_script(tmp_path):
    r = subprocess.run(
        [sys.executable, "-m", "reel_clipfind", str(EXAMPLE), "--summary"],
        capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0
    assert "clip-01" in r.stdout
