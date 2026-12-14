# Technical Details

## Installation and Local Runs

Python 3.10+ is required.

```bash
pip install -r requirements.txt
cd src
python main.py run --env=dev --dry_run
python main.py run --env=dev
```

`--dry_run` downloads or reads the real PaperVault dataset, applies title/abstract rules, secondary filters and deduplication, and previews the Issue. It does not write the cache, call Qwen translation, or write `GITHUB_ENV`.

Additional flags:

- `--all_years`: Disable the default year window and skip batch translation. PaperVault abstracts are stored and tag detection still runs.
- `--primary_only`: Accepted for command compatibility; all local rules are evaluated in one pass, so it does not change results.

## PaperVault Source

The source artifact is `cache/cache.jsonl.gz` in the public Hugging Face dataset `youngfish42/PaperVault`. The tracker synchronizes it into git-ignored `cached/papervault/` with `huggingface_hub`. No `HF_TOKEN` is required for public reads.

Each JSON line contains `conf`, `paper_name`, `paper_authors`, `paper_url`, `paper_abstract` and `paper_code`. The reader streams the gzip file. `conf` (for example `MICCAI2025`) supplies series and year; empty and `#` values become empty strings. DOI URLs populate `doi`, and `paper_code` is preferred for `related_code`.

Source controls:

- `PAPERVAULT_CACHE_PATH=/path/to/cache.jsonl.gz`: Read a specific local file without downloading.
- `PAPERVAULT_OFFLINE=1`: Reuse `cached/papervault/cache/cache.jsonl.gz` without refreshing.
- `HF_TOKEN`: Optional Hugging Face credential passed directly to `hf_hub_download`. Public reads work without it; authenticated reads can use higher Hub limits when available. `watch.yml`, `fetch-all-years.yml` and `backfill-abstracts.yml` inject `secrets.HF_TOKEN`.
- `papervault.local_path` / `papervault.offline`: Configuration equivalents; the environment variables take precedence.

If refresh fails and a downloaded tracker copy exists, the run logs a warning and uses it. A missing local copy is a hard error.

## Configuration

```yaml
papervault:
  dataset: youngfish42/PaperVault
  filename: cache/cache.jsonl.gz
  venues: [IJCAI, CVPR, MICCAI]
  title_keywords:
    - registra
    - image match|feature match|keypoint match|graph match|stereo match
    - stitch|panorama|mosaic
  abstract_keywords:
    - image registration
    - deformable registration
    - image stitch|video stitch|panorama stitch
  secondary_keywords:
    stitch|panorama|mosaic: [image, video, graph, point, camera, 3D]
    image stitch|video stitch|panorama stitch: [image, video, graph, point, camera, 3D]
  mails: ["im.young@foxmail.com"]
```

Use PaperVault series codes without years. Coverage is limited to the series and editions actually present in the dataset. PaperVault currently lacks MIA, TMI, IPMI and JBHI, so these are not configured for new monitoring; MICCAI is configured. Historical cached records for the removed series remain valid.

### Matching and secondary filtering

Text is Unicode-normalized, case-folded and tokenized after punctuation/hyphen normalization.

Title groups use `|` for OR and spaces for AND. Every token in an alternative must prefix-match a title token, but order and adjacency are not required.

Abstract groups use ordered contiguous phrases with token boundaries. The final token permits prefix expansion, so `image match` matches `image matching`; scattered occurrences such as `image` in one sentence and `matching` in another do not match.

Title and abstract matches are ORed. For IR, every matched keyword group is evaluated independently:

1. If that exact group has `secondary_keywords`, the combined title and abstract must match at least one secondary expression.
2. If the group fails, another matched group without that restriction can still accept the paper.
3. Accepted groups are recorded in `matched_fields` and `matched_keywords`, then the paper is globally deduplicated.

Secondary matching retains the existing rules: word-prefix boundaries for `image`, `video`, `graph` and `camera`, guarded `3D`/`3-D`, and substring matching for terms such as `point`.

## Cache, Translation and Tags

`cached/dblp.yaml` remains the cache path for installation and Issue-link compatibility. Old DBLP topics are the reported-paper baseline; new entries use `papervault:<VENUE>` keys.

The runner indexes all cached records by normalized title, normalized publication URL and lowercase DOI. Title normalization is Unicode/case/hyphen/whitespace/trailing-period insensitive with controlled LaTeX superscript/subscript expansion, while preserving semantic punctuation and word boundaries. URL normalization canonicalizes DOIs, unifies OpenReview forum/pdf IDs and treats HTTP/HTTPS equivalents alike. These sets are updated during scanning, preventing duplicates across rules, venues and sources. New records add `source`, `source_conf` and match metadata without requiring old-record migration.

Cached records are located independently of keyword and secondary-keyword matches. Stable URL/DOI matches take precedence and may cross publication-year boundaries. Title-only fallback requires a compatible year and exactly one candidate; ambiguous matches are skipped with a warning. Empty `abstract`, `related_code` and `doi` fields are filled without overwriting existing values. Metadata-only updates save the cache without creating an Issue.

The default year window is `[current_year - 3, current_year + 1]`. After selection:

1. Existing direct code links are retained; missing links are extracted from abstracts.
2. Conservative tag rules inspect title, abstract and venue for new papers, and tags are re-detected when a cached abstract is newly filled.
3. New and cached records with non-empty abstracts and missing `abstract_cn` enter the Qwen-MT-plus queue. Missing keys and failures leave entries eligible for later runs.

## Output and Issues

`scripts/convert_cache_to_md.py` regenerates `IR-Papers.md` from legacy and PaperVault cache entries. Venue aliases preserve display names such as NeurIPS, Machine Learning, S&P and USENIX Security. Tags and PUB/CODE links use the existing archive format.

Automatic Issues contain a per-venue linked count table, not individual titles. The rendered template is checked against GitHub's 65,536-character body limit with a safety margin and has a compact fallback. `MSG`, `ISSUE_NOTICE`, `CACHE_URL`, `IR_PAPERS_URL` and `ISSUE_TITLE_TOPICS` use the existing workflow environment contract.

## Workflows

`watch.yml` is one workflow whose identity is its file path; its top-level `name` is a display label. Replacing that file preserved the existing run history and triggers. A second scheduled watcher is not used because parallel watchers would duplicate scans, cache writes and Issues.

All paper-data workflows share `${{ github.repository }}-paper-data-write` with `cancel-in-progress: false`, serializing watch, all-years, abstract and DOI cache mutations. They use repository-local Git configuration and `git pull --rebase` followed by a normal push, never a force push.

- `.github/workflows/watch.yml`: Scheduled/push/manual PaperVault run, tag/code/translation processing, archive regeneration, cache commit and Issue creation. Permissions are `contents: write` and `issues: write`. Missing translation credentials emit a warning and only skip translation.
- `.github/workflows/fetch-all-years.yml`: Manual all-years collection with optional Issue creation and the same permissions.
- `.github/workflows/backfill-abstracts.yml`: Manual PaperVault backfill, code/tag processing and translation with `contents: write` and a 300-minute timeout.
- `.github/workflows/backfill-dois.yml`: Optional DOI maintenance with `contents: write`.

Watch and all-years jobs create or update the Issue before committing and pushing data. `update_existing: true` and `search_existing: open` make retries idempotent. Issue failure prevents the cache push so the next run retries notification; push failure can be rerun without creating a duplicate open Issue. Archive links resolve to updated content after the push completes.

The daily workflow does not call external abstract APIs.

## Maintenance Commands

```bash
python scripts/fetch_abstracts.py                 # Current-year abstract backfill + translation
python scripts/fetch_abstracts.py --year all      # All years
python scripts/fetch_abstracts.py --clean-only    # Normalize existing abstract whitespace
python scripts/fetch_related_code.py              # Existing abstract code-link scan
python scripts/fetch_tags.py                      # Backfill missing tags
python scripts/fetch_tags.py --force              # Re-detect tags
python scripts/fetch_dois.py --year all           # Optional DOI backfill
python scripts/convert_cache_to_md.py             # Regenerate archive
```

Abstract backfill uses the same stable-ID precedence and unique, year-compatible title fallback as the main runner. Abstract, code-link and DOI fields are filled independently without overwriting values, followed by code extraction, tag detection/refresh and translation. The source file is resolved only for metadata targets; translation-only runs do not download PaperVault. The cache is written only when enrichment or postprocessing changes a field.

## Project Structure

- `src/papervault.py`: Source resolution, streaming parser, matching, field conversion, identity and backfill helpers.
- `src/main.py`: One-pass orchestration, secondary filtering, deduplication, code/tag/translation processing and Issue output.
- `src/utils.py`: Issue formatting, secondary/tag rules, translation and optional DOI helpers.
- `cached/dblp.yaml`: Persistent cache with legacy and PaperVault topic keys.
- `cached/papervault/`: Git-ignored source artifact.
- `scripts/`: Archive generation and maintenance commands.
