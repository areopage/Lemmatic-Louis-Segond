#!/usr/bin/env python
"""Build Tessera legacy-tag format from stanza v2 outputs.

Input:
- *_lemmatized_tokens.tsv
- *_tessera_w_lemma.txt

Output:
- *_tessera_legacy.txt with tags like <W lemma_POS>surface</W>
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path


TAG_RE = re.compile(r'<W\s+l="([^"]*)">(.*?)</W>', flags=re.DOTALL)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--tokens",
        default="LSG_stanza_best_v2_lemmatized_tokens.tsv",
        help="Tokens TSV file",
    )
    parser.add_argument(
        "--wlemma",
        default="LSG_stanza_best_v2_tessera_w_lemma.txt",
        help="W-lemma text file",
    )
    parser.add_argument(
        "--output",
        default="LSG_stanza_best_v2_tessera_legacy.txt",
        help="Legacy output file",
    )
    return parser.parse_args()


def sanitize_key(lemma: str) -> str:
    # Tessera parse regex uses [^\\s_]+ before "_POS": avoid spaces/underscores.
    return lemma.strip().replace(" ", "-").replace("_", "-")


def load_pos_by_ref(tokens_path: Path) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    with tokens_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            ref = row["ref"]
            out.setdefault(ref, []).append((row["lemma"], row["pos"]))
    return out


def split_ref_and_body(line: str) -> tuple[str, str]:
    tag_idx = line.find("<W")
    if tag_idx >= 0:
        return line[:tag_idx].rstrip(), line[tag_idx:]
    idx = line.find(" ")
    if idx < 0:
        return line.strip(), ""
    return line[:idx], line[idx + 1 :]


def main() -> None:
    args = parse_args()
    tokens_path = Path(args.tokens).resolve()
    wlemma_path = Path(args.wlemma).resolve()
    out_path = Path(args.output).resolve()

    pos_by_ref = load_pos_by_ref(tokens_path)

    total_lines = 0
    total_tags = 0
    mismatch_refs = 0

    with wlemma_path.open("r", encoding="utf-8") as src, out_path.open(
        "w", encoding="utf-8", newline=""
    ) as dst:
        for line in src:
            total_lines += 1
            line = line.rstrip("\n")
            ref, body = split_ref_and_body(line)
            seq = pos_by_ref.get(ref, [])
            idx = 0

            def repl(m: re.Match) -> str:
                nonlocal idx, total_tags
                total_tags += 1
                surface = m.group(2)
                if idx >= len(seq):
                    return f"<W X_X>{surface}</W>"
                lemma, pos = seq[idx]
                idx += 1
                key = sanitize_key(lemma) or "x"
                pos_val = (pos or "X").replace(" ", "")
                return f"<W {key}_{pos_val}>{surface}</W>"

            new_body = TAG_RE.sub(repl, body)
            if idx != len(seq):
                mismatch_refs += 1

            dst.write(f"{ref} {new_body}\n".rstrip() + "\n")

    print(f"Lines processed: {total_lines}")
    print(f"Word tags processed: {total_tags}")
    print(f"Refs with token/tag mismatch: {mismatch_refs}")
    print(f"Wrote: {out_path}")


if __name__ == "__main__":
    main()
