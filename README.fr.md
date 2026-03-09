# Lemmatic Louis Segond (LSGFR)

Ce dépôt contient le pipeline complet pour la lemmatisation de la Bible Louis Segond (LSG) et son intégration dans l'application **Tessera**, l'explorateur de collocations grec ancien et hébreu bibliques de [Bible Parser](https://www.bibleparser.net).

## Structure du Projet

- `data/` : Fichiers sources et intermédiaires (CSV, TSV, TXT).
- `dist/` : Assets générés pour Tessera (`.js`).
- `scripts/` : Scripts Python pour la lemmatisation, la conversion et le déploiement.

## Pipeline de Lemmatisation

1. **Extraction et Lemmatisation** : Utilisation de Stanza via `scripts/lemmatize_lsg_best.py` avec des corrections manuelles définies dans `data/lemma_overrides.tsv`.
2. **Conversion au format Tessera** : Transformation vers le format `<W lemme_POS>forme</W>` via `scripts/build_tessera_legacy_from_v2.py`.
3. **Génération d'Assets** : Création des fichiers `version_lsgfr.js` et `strong_lsgfr.js` via `scripts/build_lsgfr_tessera_assets.py`.
4. **Patching UI** : Application automatique des modifications spécifiques au français dans l'interface HTML via `scripts/patch_tessera_v9d_fr.py`.

## Maintenance et Re-génération

### 1. Régénérer les assets FR
Après avoir modifié le pipeline ou les tokens, lancez :
```bash
python scripts/build_lsgfr_tessera_assets.py ^
  --legacy data/LSG_stanza_best_v2_tessera_legacy.txt ^
  --tokens data/LSG_stanza_best_v2_lemmatized_tokens.tsv ^
  --text-out dist/version_lsgfr.js ^
  --dict-out dist/strong_lsgfr.js
```

### 2. Réappliquer le patch FR sur Tessera
Si vous restaurez un fichier HTML sain :
```bash
python scripts/patch_tessera_v9d_fr.py
```

## Caractéristiques Techniques

- **Encodage** : Strictement UTF-8.
- **Normalisation** : Nettoyage générique des lemmes (suppression ponctuation, fusion des variantes parasites).
- **Badge Multi-POS** : Affichage des catégories grammaticales dans l'autosuggestion (ex: `[nom, adjectif]`).
- **Filtre POS** : Support corrigé pour le français impactant aussi le mot recherché.

## Auteur
Session du 09/03/2026
