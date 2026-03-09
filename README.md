# Lemmatic Louis Segond (LSGFR)

This repository contains the complete pipeline for the lemmatization of the Louis Segond (LSG) Bible and its integration into the **Tessera** application, the ancient Greek and biblical Hebrew collocation explorer from [Bible Parser](https://www.bibleparser.net).

## Project Structure

- `data/` : Source and intermediate files (CSV, TSV, TXT).
- `dist/` : Assets generated for Tessera (`.js`).
- `scripts/` : Python scripts for lemmatization, conversion, and deployment.

## Lemmatization Pipeline

1. **Extraction and Lemmatization** : Using Stanza via `scripts/lemmatize_lsg_best.py` with manual overrides defined in `data/lemma_overrides.tsv`.
2. **Tessera Format Conversion** : Conversion into the `<W lemma_POS>form</W>` format via `scripts/build_tessera_legacy_from_v2.py`.
3. **Asset Generation** : Creation of `version_lsgfr.js` and `strong_lsgfr.js` via `scripts/build_lsgfr_tessera_assets.py`.
4. **UI Patching** : Automatic application of French-specific UI modifications via `scripts/patch_tessera_v9d_fr.py`.

## Maintenance and Re-generation

### 1. Re-generate French Assets
After modifying the pipeline or tokens, run:
```bash
python scripts/build_lsgfr_tessera_assets.py ^
  --legacy data/LSG_stanza_best_v2_tessera_legacy.txt ^
  --tokens data/LSG_stanza_best_v2_lemmatized_tokens.tsv ^
  --text-out dist/version_lsgfr.js ^
  --dict-out dist/strong_lsgfr.js
```

### 2. Re-apply French Patch to Tessera
If you restore a clean HTML file:
```bash
python scripts/patch_tessera_v9d_fr.py
```

## Technical Features

- **Encoding** : Strict UTF-8.
- **Normalization** : Generic lemma cleaning (punctuation removal, noise merging).
- **Multi-POS Badge** : Grammar category display in autosuggestion (e.g., `[noun, adjective]`).
- **POS Filter** : Corrected French support affecting search results as well.

## Author
Session of March 9, 2026
