#!/usr/bin/env python
"""Lemmatize Louis Segond TSV and export Tessera-friendly files.

Input expected:
- Tab-separated file with columns:
  ref, livre, chapitre, verset, passage

Outputs:
- <prefix>_lemmatized_tokens.tsv
- <prefix>_tessera_w_lemma.txt
"""

from __future__ import annotations

import argparse
import csv
import html
from pathlib import Path

import spacy


REQUIRED_COLUMNS = {"ref", "livre", "chapitre", "verset", "passage"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lemmatize Louis Segond TSV")
    parser.add_argument(
        "--input",
        default="LSG.csv",
        help="Input TSV path (default: LSG.csv)",
    )
    parser.add_argument(
        "--model",
        default="fr_core_news_md",
        help="spaCy French model (default: fr_core_news_md)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=256,
        help="spaCy pipe batch size (default: 256)",
    )
    parser.add_argument(
        "--output-prefix",
        default="LSG",
        help="Prefix for output filenames (default: LSG)",
    )
    return parser.parse_args()


def has_letter(text: str) -> bool:
    return any(ch.isalpha() for ch in text)


def clean_for_nlp(text: str) -> str:
    # The source contains many grave apostrophes (`), normalize for French NLP.
    return text.replace("`", "'")


def safe_lemma(token) -> str:
    lemma = (token.lemma_ or "").strip()
    if not lemma or lemma == "-PRON-":
        lemma = token.lower_
    return lemma.replace("’", "'").lower()


def load_rows(input_path: Path) -> list[dict[str, str]]:
    with input_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames is None:
            raise ValueError("Input file has no header row.")
        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            missing_s = ", ".join(sorted(missing))
            raise ValueError(f"Missing required columns: {missing_s}")
        return list(reader)


def main() -> None:
    args = parse_args()
    input_path = Path(args.input).resolve()
    out_dir = input_path.parent

    rows = load_rows(input_path)
    if not rows:
        raise ValueError("Input file has no data rows.")

    try:
        nlp = spacy.load(args.model, disable=["ner"])
    except OSError as exc:
        raise SystemExit(
            f"Cannot load spaCy model '{args.model}'. "
            f"Install with: python -m spacy download {args.model}"
        ) from exc

    token_out_path = out_dir / f"{args.output_prefix}_lemmatized_tokens.tsv"
    tagged_out_path = out_dir / f"{args.output_prefix}_tessera_w_lemma.txt"

    with token_out_path.open("w", encoding="utf-8", newline="") as token_f, tagged_out_path.open(
        "w", encoding="utf-8", newline=""
    ) as tagged_f:
        token_writer = csv.writer(token_f, delimiter="\t")
        token_writer.writerow(
            ["ref", "livre", "chapitre", "verset", "token_idx", "token", "lemma", "pos"]
        )

        passages = (clean_for_nlp(r["passage"]) for r in rows)
        for row, doc in zip(rows, nlp.pipe(passages, batch_size=args.batch_size), strict=True):
            ref = row["ref"]
            verse_token_idx = 0
            tagged_parts: list[str] = []

            for tok in doc:
                if tok.is_space:
                    continue

                surface = tok.text
                space = tok.whitespace_
                surface_xml = html.escape(surface, quote=False)

                if has_letter(surface):
                    verse_token_idx += 1
                    lemma = safe_lemma(tok)
                    lemma_xml = html.escape(lemma, quote=True)
                    tagged_parts.append(f'<W l="{lemma_xml}">{surface_xml}</W>{space}')
                    token_writer.writerow(
                        [
                            ref,
                            row["livre"],
                            row["chapitre"],
                            row["verset"],
                            verse_token_idx,
                            surface,
                            lemma,
                            tok.pos_ or "X",
                        ]
                    )
                else:
                    tagged_parts.append(f"{surface_xml}{space}")

            tagged_line = "".join(tagged_parts).strip()
            tagged_f.write(f"{ref} {tagged_line}\n")

    print(f"Input rows: {len(rows)}")
    print(f"Wrote: {token_out_path}")
    print(f"Wrote: {tagged_out_path}")


if __name__ == "__main__":
    main()
