#!/usr/bin/env python
"""Generate Tessera JS assets for the French LSG corpus.

Inputs:
- LSG_stanza_best_v2_tessera_legacy.txt
- LSG_stanza_best_v2_lemmatized_tokens.tsv

Outputs:
- version_lsgfr.js (window.lsgfrjson = {...})
- strong_lsgfr.js (window.strong_lsgfr = {...})
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


TAG_RE = re.compile(r"<W\s+([^\s_]+)_([^>]+)>(.*?)</W>", flags=re.DOTALL)

# Deterministic tie-break order when POS counts are equal.
POS_PRIORITY = [
    "PROPN",
    "NOUN",
    "ADJ",
    "VERB",
    "AUX",
    "ADV",
    "ADP",
    "DET",
    "PRON",
    "CCONJ",
    "SCONJ",
    "INTJ",
    "NUM",
    "PART",
    "X",
]
POS_RANK = {pos: i for i, pos in enumerate(POS_PRIORITY)}


def map_ud_to_tessera_pos(pos: str) -> str:
    p = (pos or "X").upper()
    if p in {"NOUN", "PROPN"}:
        return "N"
    if p in {"VERB", "AUX"}:
        return "V"
    if p == "ADJ":
        return "A"
    if p == "ADV":
        return "ADV"
    if p == "ADP":
        return "PREP"
    if p in {"CCONJ", "SCONJ"}:
        return "CONJ"
    if p == "PRON":
        return "P"
    if p == "DET":
        return "T"
    return "X"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--legacy",
        default="LSG_stanza_best_v2_tessera_legacy.txt",
        help="Legacy-tag source file",
    )
    parser.add_argument(
        "--tokens",
        default="LSG_stanza_best_v2_lemmatized_tokens.tsv",
        help="Lemmatized tokens TSV source",
    )
    parser.add_argument(
        "--text-out",
        default="version_lsgfr.js",
        help="Output JS text corpus file",
    )
    parser.add_argument(
        "--dict-out",
        default="strong_lsgfr.js",
        help="Output JS dictionary file",
    )
    return parser.parse_args()


def strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def betacode_like(text: str) -> str:
    base = strip_accents(text.lower())
    return "".join(ch for ch in base if "a" <= ch <= "z")


def split_ref_and_body(line: str) -> tuple[str, str]:
    idx = line.find("<W")
    if idx < 0:
        return line.strip(), ""
    return line[:idx].rstrip(), line[idx:]


def canonicalize_lemma(raw: str) -> str:
    """Canonicalize lemma keys in a generic way.

    Goals:
    - Collapse punctuation variants (e.g. "éternel:", "éternel:..." -> "éternel")
    - Preserve meaningful internal apostrophes/hyphens
    - Keep compatibility with parsePassage regex ([^\\s_]+ before _POS)
    """
    if not raw:
        return ""

    lemma = unicodedata.normalize("NFC", raw).strip()
    # Drop leading/trailing punctuation noise, while keeping inner punctuation.
    lemma = re.sub(r"^[^\wÀ-ÖØ-öø-ÿ]+", "", lemma, flags=re.UNICODE)
    lemma = re.sub(r"[^\wÀ-ÖØ-öø-ÿ]+$", "", lemma, flags=re.UNICODE)
    # Normalize separators used in IDs.
    lemma = lemma.replace("_", "-")
    lemma = re.sub(r"\s+", "-", lemma)
    lemma = re.sub(r"-{2,}", "-", lemma).strip("-")
    return lemma.lower()


def pick_dominant_pos(counter: Counter[str]) -> str:
    if not counter:
        return "X"
    return max(counter.items(), key=lambda kv: (kv[1], -POS_RANK.get(kv[0], 999)))[0]


def pick_pos_list(counter: Counter[str]) -> list[str]:
    if not counter:
        return ["X"]
    total = sum(counter.values())
    dominant = pick_dominant_pos(counter)

    # Keep meaningful alternations while excluding very rare tagging noise.
    kept = [
        pos
        for pos, count in counter.items()
        if count >= 2 and (count / total) >= 0.01
    ]
    if dominant not in kept:
        kept.append(dominant)

    kept = sorted(
        set(kept),
        key=lambda p: (-counter[p], POS_RANK.get(p, 999)),
    )
    return kept[:4]


def build_text_data(legacy_path: Path) -> tuple[dict[str, dict[str, str]], set[str]]:
    out: dict[str, dict[str, str]] = {}
    keys: set[str] = set()

    with legacy_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            ref, body = split_ref_and_body(line)
            if not ref:
                continue

            def repl(m: re.Match[str]) -> str:
                key, pos, surface = m.group(1), (m.group(2) or "X"), m.group(3)
                canon = canonicalize_lemma(key) or "x"
                pos_u = pos.upper() or "X"
                keys.add(canon)
                return f"<W {canon}_{pos_u}>{surface}</W>"

            canon_body = TAG_RE.sub(repl, body)
            out[ref] = {"passage": canon_body}

    return out, keys


def build_dict_data(tokens_path: Path) -> dict[str, dict[str, str]]:
    freq: Counter[str] = Counter()
    pos_by_key: dict[str, Counter[str]] = defaultdict(Counter)

    with tokens_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            lemma = canonicalize_lemma((row.get("lemma") or ""))
            if not lemma:
                continue
            pos = map_ud_to_tessera_pos((row.get("pos") or "X").strip())
            freq[lemma] += 1
            pos_by_key[lemma][pos] += 1

    out: dict[str, dict[str, str]] = {}
    for key in sorted(freq.keys()):
        pos_counter = pos_by_key[key]
        pos = pick_dominant_pos(pos_counter)
        pos_list = pick_pos_list(pos_counter)
        out[key] = {
            "g": key,
            "d": key,
            "b": betacode_like(key),
            "p": pos,
            "ps": pos_list,
        }
    return out


def write_js_assignment(path: Path, target_name: str, data: object) -> None:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_text(f"window.{target_name} = {payload};\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    legacy_path = Path(args.legacy).resolve()
    tokens_path = Path(args.tokens).resolve()
    text_out = Path(args.text_out).resolve()
    dict_out = Path(args.dict_out).resolve()

    text_data, text_keys = build_text_data(legacy_path)
    dict_data = build_dict_data(tokens_path)

    # Ensure every key used in canonicalized text has a dictionary entry.
    for key in sorted(text_keys):
        if key not in dict_data:
            dict_data[key] = {
                "g": key,
                "d": key,
                "b": betacode_like(key),
                "p": "X",
                "ps": ["X"],
            }

    write_js_assignment(text_out, "lsgfrjson", text_data)
    write_js_assignment(dict_out, "strong_lsgfr", dict_data)

    print(f"Verses: {len(text_data)}")
    print(f"Dict entries: {len(dict_data)}")
    print(f"Wrote: {text_out}")
    print(f"Wrote: {dict_out}")


if __name__ == "__main__":
    main()
