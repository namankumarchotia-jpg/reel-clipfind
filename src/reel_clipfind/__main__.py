"""Command line: reel-clipfind transcript.json [--count N]
[--min-seconds S] [--max-seconds S] [--summary] [--out out.json]

``transcript.json`` is ``{"segments": [{"start", "end", "text"}, ...]}``.
Prints the ranked clips as JSON, or a short summary with ``--summary``.
Exits non-zero with a plain error when the file is missing, unreadable,
or has no segments.
"""

import argparse
import json
import sys
from pathlib import Path

from .clipfind import find_clips


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="reel-clipfind",
        description="Rank the best clip windows in a transcript "
                    "(heuristic only — no model, no key).")
    p.add_argument("transcript", type=Path,
                   help="transcript JSON file with a segments list")
    p.add_argument("--count", type=int, default=5,
                   help="how many clips to return (default 5)")
    p.add_argument("--min-seconds", type=float, default=15,
                   help="shortest clip in seconds (default 15)")
    p.add_argument("--max-seconds", type=float, default=60,
                   help="longest clip in seconds (default 60)")
    p.add_argument("--band-bonus", type=float, default=1.0,
                   help="extra score for 20–30 second clips (default 1.0)")
    p.add_argument("--summary", action="store_true",
                   help="print a short human-readable summary instead of JSON")
    p.add_argument("--out", type=Path, default=None,
                   help="write the JSON result to this file")
    args = p.parse_args(argv)

    if not args.transcript.exists():
        print(f"error: transcript file not found: {args.transcript}",
              file=sys.stderr)
        return 2
    try:
        transcript = json.loads(args.transcript.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        print(f"error: could not read transcript file "
              f"{args.transcript}: {e}", file=sys.stderr)
        return 2
    try:
        result = find_clips(transcript, count=args.count,
                            min_seconds=args.min_seconds,
                            max_seconds=args.max_seconds,
                            band_bonus=args.band_bonus)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    if args.out:
        args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    if args.summary:
        print(f"ranker: {result['ranker']} — {len(result['clips'])} clip(s)")
        for c in result["clips"]:
            print(f"{c['id']}: {c['start']}-{c['end']}s "
                  f"overall {c['scores']['overall']}/10 "
                  f"retention {c['retention']}/10 — {c['title']}")
    else:
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
