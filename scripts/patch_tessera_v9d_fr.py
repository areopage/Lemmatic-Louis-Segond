#!/usr/bin/env python
from __future__ import annotations

import re
from pathlib import Path


HTML_PATH = Path(r"C:/Users/areop/Desktop/LSG - LEMM/Tessera_v9d.html")


def sub_once(text: str, pattern: str, repl: str, flags: int = 0) -> str:
    out, n = re.subn(pattern, repl, text, count=1, flags=flags)
    if n != 1:
        raise RuntimeError(f"Pattern not found (or not unique): {pattern[:80]}...")
    return out


def main() -> None:
    text = HTML_PATH.read_text(encoding="utf-8")

    # 1) POS_LABEL with UD mapping
    if "const udMap = {" not in text:
        text = sub_once(
            text,
            r"const POS_LABEL = \(tag\) => \{.*?return 'X';\r?\n\s*\};",
            """const POS_LABEL = (tag) => {
            if (!tag) return 'X';
            const ud = String(tag).toUpperCase();
            const udMap = {
                NOUN: 'N',
                PROPN: 'N',
                VERB: 'V',
                AUX: 'V',
                ADJ: 'A',
                ADV: 'ADV',
                ADP: 'PREP',
                CCONJ: 'CONJ',
                SCONJ: 'CONJ',
                PRON: 'P',
                DET: 'T',
                PART: 'X',
                INTJ: 'X',
                NUM: 'X',
                PUNCT: 'X',
                SYM: 'X',
                X: 'X'
            };
            if (udMap[ud]) return udMap[ud];
            if (tag.includes('-')) tag = tag.split('-')[0];
            if (tag.includes('/')) tag = tag.substring(tag.indexOf('/') + 1);
            if (['PREP', 'CONJ', 'ADV', 'PRT'].includes(tag)) return tag;
            const c = tag.charAt(0).toUpperCase();
            if ('NVATPR'.includes(c)) return c;
            return 'X';
        };""",
            flags=re.DOTALL,
        )

    # 2) POS_FR_BADGE helper
    if "const POS_FR_BADGE" not in text:
        text = sub_once(
            text,
            r"(const POS_HUMAN = .*?;\r?\n)",
            r"""\1        const POS_FR_BADGE = (ud) => ({
            PROPN: 'nom propre',
            NOUN: 'nom',
            ADJ: 'adjectif',
            VERB: 'verbe',
            AUX: 'verbe',
            ADV: 'adverbe',
            ADP: 'préposition',
            DET: 'déterminant',
            PRON: 'pronom',
            CCONJ: 'conjonction',
            SCONJ: 'conjonction',
            INTJ: 'interjection',
            NUM: 'numéral',
            PART: 'particule',
            X: 'autre'
        }[(ud || '').toUpperCase()] || 'autre');
""",
        )

    # 3) LSGFR strong/lang handling in dictionary aggregation
    if "const isFrench = id === 'LSGFR';" not in text:
        text = text.replace(
            "const isHebrew = id === 'BHS';",
            "const isHebrew = id === 'BHS';\n                    const isFrench = id === 'LSGFR';",
            1,
        )

    text = text.replace(
        "const strong = isHebrew ? key : `G${key}`;",
        "const strong = isHebrew ? key : (isFrench ? `F${key}` : `G${key}`);",
    )

    text = text.replace(
        "const entry = { strong, lang: isHebrew ? 'H' : 'G', original: isHebrew ? (e.l || '') : (e.g || '').split(',')[0].trim(), french: (e.d || '').trim(), betas: [], base: '' };",
        """const entry = {
                                strong,
                                lang: isHebrew ? 'H' : (isFrench ? 'F' : 'G'),
                                original: isHebrew ? (e.l || '') : (e.g || '').split(',')[0].trim(),
                                french: (e.d || '').trim(),
                                posHint: isFrench ? ((e.p || '').toUpperCase()) : '',
                                betas: [],
                                base: ''
                            };""",
    )

    # 4) renderSuggestions FR badge and query fill
    if "const badge = it.lang === 'F' ? POS_FR_BADGE(it.posHint) : it.strong;" not in text:
        text = text.replace(
            "div.innerHTML = `<div><b>${originalHTML}</b> <span class=\"muted\">[${it.strong}]</span></div><div class=\"hint\">${frenchHTML}</div>`;",
            """const showFrench = !!it.french && (it.french.trim().toLowerCase() !== it.original.trim().toLowerCase());
                const badge = it.lang === 'F' ? POS_FR_BADGE(it.posHint) : it.strong;
                div.innerHTML = `<div><b>${originalHTML}</b> <span class="muted">[${badge}]</span></div>${showFrench ? `<div class="hint">${frenchHTML}</div>` : ''}`;""",
        )

    text = text.replace(
        "UI.q.value = `${it.original} â€“ ${it.french || ''}`;",
        "UI.q.value = it.lang === 'F' ? it.original : `${it.original} â€“ ${it.french || ''}`;",
    )

    # 5) parsePassage LSGFR handling
    if "const isFrench = corpusId === 'LSGFR';" not in text:
        text = text.replace(
            "const isHebrew = corpusId === 'BHS';",
            "const isHebrew = corpusId === 'BHS';\n            const isFrench = corpusId === 'LSGFR';",
            1,
        )

    text = text.replace(
        "const strong = isHebrew ? m[1] : `G${m[1]}`;",
        "const strong = isHebrew ? m[1] : (isFrench ? `F${m[1]}` : `G${m[1]}`);",
    )

    text = text.replace(
        "out.push({ strong, pos, surface, tag: m[2], lang: isHebrew ? 'H' : 'G' });",
        "out.push({ strong, pos, surface, tag: m[2], lang: isHebrew ? 'H' : (isFrench ? 'F' : 'G') });",
    )

    HTML_PATH.write_text(text, encoding="utf-8")
    print("patched", HTML_PATH)


if __name__ == "__main__":
    main()
