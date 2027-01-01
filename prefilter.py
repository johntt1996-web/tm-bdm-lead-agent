#!/usr/bin/env python3
"""Cheap keyword pre-filter: decide which raw records are worth sending to the AI.

Usage:
  python3 prefilter.py FILE_OR_FOLDER [...] [--threshold 3]

No AI, no internet. Scores each raw text by highway/TM keywords; householder and
minor applications are dropped before they cost an AI call.
"""
import argparse, re, sys
from pathlib import Path

POSITIVE = {  # pattern: weight
    r"\bs\.?\s?278\b|section 278": 4, r"\bs\.?\s?38\b|section 38": 3,
    r"construction (traffic )?management plan|\bctmp\b": 4,
    r"temporary traffic (signals|management|lights)|traffic management": 4,
    r"(lane|road|footway|carriageway) closure|close[ds]? the (road|footway)": 4,
    r"chapter 8": 3, r"highway works|works (in|on|to) the (public )?highway": 3,
    r"(new|altered|signalised) (vehicular |vehicle )?access|access junction|new junction|roundabout": 3,
    r"resurfacing|carriageway|surface dressing|footway (works|reconstruction)": 3,
    r"utility|utilities|water main|gas main|cable laying|ducting|fibre": 2,
    r"drainage": 1, r"scaffold(ing)? (on|over) the (highway|footway)|crane oversail|hoarding": 2,
    r"demolition": 1, r"main contractor|principal contractor": 2, r"\bnight (working|works)\b": 2,
    r"£\s?\d": 1, r"\bA\d{1,4}\b": 1,
}
NEGATIVE = {
    r"/HOU\b|householder": -6, r"rear extension|side extension|loft conversion|dormer|conservatory|garage conversion": -4,
    r"advertisement consent|/ADV\b": -4, r"tree works|works to trees|/TPO\b": -4,
    r"discharge of condition|/DOC\b|non-material amendment|/NMA\b": -3, r"\bMr\b|\bMrs\b|\bMs\b|\bMiss\b": -1,
}


def score(text):
    hits, s = [], 0
    for pat, w in {**POSITIVE, **NEGATIVE}.items():
        m = re.search(pat, text, re.I if pat != r"\bA\d{1,4}\b" else 0)
        if m:
            s += w
            hits.append(f"{w:+d} \"{m.group(0).strip()}\"")
    return s, hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--threshold", type=int, default=3)
    a = ap.parse_args()
    files = []
    for p in map(Path, a.paths):
        files += sorted(p.glob("*.txt")) if p.is_dir() else [p]
    for f in files:
        s, hits = score(f.read_text(errors="ignore"))
        verdict = "SEND TO AI" if s >= a.threshold else "DROP"
        print(f"{verdict:10} {s:+3d}  {f.name}")
        for h in hits:
            print(f"             {h}")


if __name__ == "__main__":
    main()
