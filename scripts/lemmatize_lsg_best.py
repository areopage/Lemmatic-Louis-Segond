#!/usr/bin/env python
"""Higher-accuracy French lemmatization pipeline for Louis Segond.

Main choices:
- Stanza for FR tokenize/POS/lemma.
- Auto-correction of capitalization bias (e.g. "Viens" mislabeled PROPN).
- Tessera-friendly output with <W l="...">surface</W>.
"""

from __future__ import annotations

import argparse
import csv
import html
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import stanza


REQUIRED_COLUMNS = {"ref", "livre", "chapitre", "verset", "passage"}


@dataclass
class WordToken:
    ref: str
    livre: str
    chapitre: str
    verset: str
    surface: str
    norm_key: str
    lemma: str
    pos: str
    corrected: str = ""


@dataclass
class VersePart:
    gap_before: str
    raw_token: str
    prefix: str
    core: str
    suffix: str
    word_idx: int | None = None


@dataclass
class VerseRecord:
    ref: str
    parts: list[VersePart]
    tail: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lemmatize Louis Segond TSV with Stanza")
    parser.add_argument("--input", default="LSG.csv", help="Input TSV path")
    parser.add_argument("--output-prefix", default="LSG_stanza_best", help="Output filename prefix")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=128,
        help="Stanza bulk_process batch size",
    )
    parser.add_argument(
        "--auto-fix-min-count",
        type=int,
        default=3,
        help="Min non-PROPN observations to auto-fix PROPN capitalization errors",
    )
    parser.add_argument(
        "--auto-fix-min-ratio",
        type=float,
        default=0.75,
        help="Min dominant ratio to auto-fix PROPN capitalization errors",
    )
    parser.add_argument(
        "--auto-fix",
        action="store_true",
        help="Enable automatic PROPN->non-PROPN capitalization corrections",
    )
    parser.add_argument(
        "--overrides",
        default="lemma_overrides.tsv",
        help="Optional TSV overrides with header: form<TAB>lemma<TAB>pos",
    )
    return parser.parse_args()


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if not reader.fieldnames:
            raise ValueError("Input file has no header row.")
        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
        return list(reader)


def clean_text(text: str) -> str:
    # Normalize legacy apostrophe used in the source (` -> ').
    return text.replace("`", "'")


def normalize_form(text: str) -> str:
    return text.replace("’", "'").replace("`", "'").lower()


def normalize_lemma(lemma: str, fallback_surface: str) -> str:
    base = (lemma or "").strip()
    if not base:
        base = fallback_surface
    return normalize_form(base)


def has_letter(text: str) -> bool:
    return any(ch.isalpha() for ch in text)


def split_affixes(raw: str) -> tuple[str, str, str]:
    if not raw:
        return "", "", ""

    start = None
    end = None
    for i, ch in enumerate(raw):
        if ch.isalnum():
            start = i
            break
    if start is None:
        return "", "", raw

    for j in range(len(raw) - 1, -1, -1):
        if raw[j].isalnum():
            end = j
            break
    assert end is not None

    # Keep trailing apostrophe in forms like d'
    while end + 1 < len(raw) and raw[end + 1] in ("'", "’", "`"):
        end += 1

    prefix = raw[:start]
    core = raw[start : end + 1]
    suffix = raw[end + 1 :]
    return prefix, core, suffix


def iter_chunks(items: list[dict[str, str]], size: int) -> Iterable[list[dict[str, str]]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def load_overrides(path: Path) -> dict[str, tuple[str | None, str | None]]:
    if not path.exists():
        return {}

    out: dict[str, tuple[str | None, str | None]] = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        headers = set(reader.fieldnames or [])
        if "form" not in headers:
            raise ValueError("Overrides file must have at least a 'form' column.")
        for row in reader:
            form = normalize_form((row.get("form") or "").strip())
            if not form:
                continue
            lemma = (row.get("lemma") or "").strip()
            pos = (row.get("pos") or "").strip().upper()
            out[form] = (
                normalize_form(lemma) if lemma else None,
                pos if pos else None,
            )
    return out


def pick_word_analysis(token) -> tuple[str, str]:
    words = token.words or []
    if not words:
        return "", "X"
    word = next((w for w in words if (w.upos or "") != "PUNCT"), words[0])
    return word.lemma or "", word.upos or "X"


def main() -> None:
    args = parse_args()
    input_path = Path(args.input).resolve()
    out_dir = input_path.parent

    rows = read_rows(input_path)
    if not rows:
        raise ValueError("No data rows in input.")

    overrides = load_overrides((out_dir / args.overrides).resolve())

    stanza.download("fr", processors="tokenize,pos,lemma", verbose=False)
    nlp = stanza.Pipeline(
        lang="fr",
        processors="tokenize,pos,lemma",
        use_gpu=False,
        verbose=False,
    )

    word_tokens: list[WordToken] = []
    verses: list[VerseRecord] = []

    for chunk in iter_chunks(rows, args.batch_size):
        texts = [clean_text(r["passage"]) for r in chunk]
        docs = nlp.bulk_process(texts)
        for row, doc in zip(chunk, docs, strict=True):
            parts: list[VersePart] = []
            prev_end = 0
            ref = row["ref"]

            for sent in doc.sentences:
                for tok in sent.tokens:
                    start = tok.start_char if tok.start_char is not None else prev_end
                    end = tok.end_char if tok.end_char is not None else start + len(tok.text)
                    gap = doc.text[prev_end:start]
                    raw_tok = doc.text[start:end]
                    prev_end = end

                    prefix, core, suffix = split_affixes(raw_tok)
                    word_idx = None
                    if has_letter(core):
                        raw_lemma, pos = pick_word_analysis(tok)
                        lemma = normalize_lemma(raw_lemma, core)
                        norm_key = normalize_form(core)
                        word_idx = len(word_tokens)
                        word_tokens.append(
                            WordToken(
                                ref=ref,
                                livre=row["livre"],
                                chapitre=row["chapitre"],
                                verset=row["verset"],
                                surface=core,
                                norm_key=norm_key,
                                lemma=lemma,
                                pos=pos,
                            )
                        )

                    parts.append(
                        VersePart(
                            gap_before=gap,
                            raw_token=raw_tok,
                            prefix=prefix,
                            core=core,
                            suffix=suffix,
                            word_idx=word_idx,
                        )
                    )

            verses.append(VerseRecord(ref=ref, parts=parts, tail=doc.text[prev_end:]))

    auto_fix_count = 0
    if args.auto_fix:
        # Optional auto-correction for likely capitalization errors.
        non_propn_stats: dict[str, Counter[tuple[str, str]]] = defaultdict(Counter)
        for wt in word_tokens:
            if wt.pos != "PROPN":
                non_propn_stats[wt.norm_key][(wt.pos, wt.lemma)] += 1

        dominant_non_propn: dict[str, tuple[str, str]] = {}
        for key, counter in non_propn_stats.items():
            total = sum(counter.values())
            (best_pos, best_lemma), best_count = counter.most_common(1)[0]
            if total >= args.auto_fix_min_count and (best_count / total) >= args.auto_fix_min_ratio:
                dominant_non_propn[key] = (best_pos, best_lemma)

        for wt in word_tokens:
            if wt.pos == "PROPN" and wt.norm_key in dominant_non_propn:
                wt.pos, wt.lemma = dominant_non_propn[wt.norm_key]
                wt.corrected = "auto_case_fix"
                auto_fix_count += 1

    manual_fix_count = 0
    if overrides:
        for wt in word_tokens:
            ov = overrides.get(wt.norm_key)
            if not ov:
                continue
            lemma, pos = ov
            changed = False
            if lemma and lemma != wt.lemma:
                wt.lemma = lemma
                changed = True
            if pos and pos != wt.pos:
                wt.pos = pos
                changed = True
            if changed:
                wt.corrected = "manual_override"
                manual_fix_count += 1

    token_out = out_dir / f"{args.output_prefix}_lemmatized_tokens.tsv"
    tagged_out = out_dir / f"{args.output_prefix}_tessera_w_lemma.txt"
    fixes_out = out_dir / f"{args.output_prefix}_fixes.tsv"

    with token_out.open("w", encoding="utf-8", newline="") as tf, tagged_out.open(
        "w", encoding="utf-8", newline=""
    ) as wf, fixes_out.open("w", encoding="utf-8", newline="") as ff:
        token_writer = csv.writer(tf, delimiter="\t")
        token_writer.writerow(
            ["ref", "livre", "chapitre", "verset", "token_idx", "token", "lemma", "pos"]
        )
        fix_writer = csv.writer(ff, delimiter="\t")
        fix_writer.writerow(["ref", "token", "lemma", "pos", "fix_type"])

        for verse in verses:
            idx = 0
            line_parts = [f"{verse.ref} "]
            for part in verse.parts:
                line_parts.append(part.gap_before)
                if part.word_idx is None:
                    line_parts.append(html.escape(part.raw_token, quote=False))
                    continue

                wt = word_tokens[part.word_idx]
                idx += 1

                if part.prefix:
                    line_parts.append(html.escape(part.prefix, quote=False))
                line_parts.append(
                    f'<W l="{html.escape(wt.lemma, quote=True)}">'
                    f"{html.escape(wt.surface, quote=False)}</W>"
                )
                if part.suffix:
                    line_parts.append(html.escape(part.suffix, quote=False))

                token_writer.writerow(
                    [
                        wt.ref,
                        wt.livre,
                        wt.chapitre,
                        wt.verset,
                        idx,
                        wt.surface,
                        wt.lemma,
                        wt.pos,
                    ]
                )
                if wt.corrected:
                    fix_writer.writerow([wt.ref, wt.surface, wt.lemma, wt.pos, wt.corrected])

            line_parts.append(verse.tail)
            wf.write("".join(line_parts).strip() + "\n")

    print(f"Input rows: {len(rows)}")
    print(f"Word tokens: {len(word_tokens)}")
    print(f"Auto fix enabled: {args.auto_fix}")
    print(f"Auto fixes: {auto_fix_count}")
    print(f"Manual overrides applied: {manual_fix_count}")
    print(f"Wrote: {token_out}")
    print(f"Wrote: {tagged_out}")
    print(f"Wrote: {fixes_out}")


if __name__ == "__main__":
    main()
