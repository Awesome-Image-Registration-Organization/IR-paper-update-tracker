# Agent Guidance for IR-paper-update-tracker

> Keep this file synchronized with architecture, matching, cache and workflow changes.

## Project Overview

IR-paper-update-tracker tracks Image Registration papers from the Hugging Face dataset [`youngfish42/PaperVault`](https://huggingface.co/datasets/youngfish42/PaperVault). It is a satellite project of [awesome-image-registration](https://github.com/Awesome-Image-Registration-Organization/awesome-image-registration).

### Workflow

1. GitHub Actions runs daily, on pushes to `main`, and manually.
2. `src/main.py` synchronizes and streams PaperVault `cache/cache.jsonl.gz` once.
3. Records pass venue/year filters and compiled title/abstract rules.
4. Each matched keyword group independently undergoes optional IR secondary-keyword filtering to decide whether a new paper is accepted.
5. Normalized title, URL and DOI identities prevent duplicate reports and locate cached records independently of keyword/secondary filtering. Empty `abstract`, `related_code` and `doi` fields are filled without overwriting values.
6. New papers receive code links and tags; cached papers with newly filled abstracts have tags re-detected. New and cached papers with missing translations enter the Qwen-MT-plus queue. Only new papers trigger Issues.
7. The workflow regenerates `IR-Papers.md`, commits data and creates a per-venue summary Issue.

## Tech Stack

- Python 3.10+
- `fire`, `requests`, `loguru`, `ezkfg`, `pyyaml`, `python-dotenv`
- `huggingface_hub` for dataset reads
- `openai` for Qwen-MT-plus translation
- GitHub Actions

## Structure

- `src/papervault.py`: source resolution, streaming parser, metadata conversion, compiled matcher, identity deduplication and backfill.
- `src/main.py`: one-pass orchestration, secondary filtering, code/tag/translation processing, cache and Issue output.
- `src/utils.py`: secondary-keyword rules, tag rules, Issue rendering, translation and optional DOI helpers.
- `cached/dblp.yaml`: historical-name persistent cache with legacy and PaperVault keys.
- `cached/papervault/`: git-ignored dataset download.
- `scripts/fetch_abstracts.py`: PaperVault abstract/code backfill, tag detection and translation.
- `scripts/fetch_related_code.py`: abstract GitHub-link extraction.
- `scripts/fetch_tags.py`: tag backfill/re-detection.
- `scripts/fetch_dois.py`: optional DOI maintenance.
- `scripts/convert_cache_to_md.py`: `IR-Papers.md` renderer.

## PaperVault Source and Performance

Default source: `youngfish42/PaperVault`, file `cache/cache.jsonl.gz`.

Records contain `conf`, `paper_name`, `paper_authors`, `paper_url`, `paper_abstract`, `paper_code`. Parse `MICCAI2025` as series `MICCAI`, year `2025`; normalize `#` to empty. Prefer direct `paper_code` and extract DOI from DOI URLs.

Keep processing streaming. `KeywordMatcher` precompiles title tokens and combines all abstract phrases into one regular expression. Do not normalize the full abstract separately for every keyword group; that made real scans take several minutes.

Source controls:

- `PAPERVAULT_CACHE_PATH`: explicit local JSONL.gz, no download.
- `PAPERVAULT_OFFLINE=1`: reuse the tracker download without refresh.
- `HF_TOKEN`: Optional Hugging Face credential passed directly to `hf_hub_download`. Public reads work without it; authenticated reads can use higher Hub limits when available. `watch.yml`, `fetch-all-years.yml` and `backfill-abstracts.yml` inject `secrets.HF_TOKEN`.
- `papervault.local_path` / `papervault.offline`: config equivalents.

Refresh failures may use an existing local copy with a warning; missing local data is fatal.

## Configuration

```yaml
papervault:
  dataset: youngfish42/PaperVault
  filename: cache/cache.jsonl.gz
  venues: [IJCAI, CVPR, MICCAI]
  title_keywords:
    - registra
    - image match|feature match|keypoint match|graph match|stereo match
    - optical flow|scene flow
  abstract_keywords:
    - image registration
    - deformable registration
    - point cloud registration
  secondary_keywords:
    stitch|panorama|mosaic: [image, video, graph, point, camera, 3D]
  mails: ["im.young@foxmail.com"]
```

Use PaperVault series codes without years. Important aliases: `NIPS → NeurIPS`, `MLJ → Machine Learning`, `SP → S&P`, `USS → USENIX Security`, `EUROSYS → EuroSys`, `MLSYS → MLSys`.

PaperVault currently contains MICCAI but not MIA, TMI, IPMI or JBHI. New monitoring therefore excludes those four series. Their historical cached records remain valid and must retain archive mappings.

## Matching Rules

Normalize Unicode, case, punctuation, hyphens and whitespace before matching.

### Title

- `|` is OR; spaces are AND.
- Every token in an alternative must prefix-match a title token.
- Order and adjacency are not required.

This retains DBLP-like stems such as `registra` matching `registration` and `image match` matching `image matching`.

### Abstract

- `|` is OR.
- Tokens must be ordered and contiguous with token boundaries.
- The last token can prefix-match later word forms.
- Phrases must be specific enough to establish topical relevance on their own.

IR deliberately keeps broad `image/feature/graph/stereo match`, `optical flow|scene flow` and `deformation field` as title rules, not abstract-only rules. Real dry-runs showed that abstract-only use admitted many video generation, tracking, recognition and reconstruction papers that merely used those techniques. Abstract search retains registration variants, stitching, iterative closest point, atlas construction and motion correction.

Title and abstract results are ORed. Match evidence is stored in `matched_fields` and `matched_keywords`.

## IR Secondary Keywords

`secondary_keywords` maps an exact keyword-group string to additional expressions.

For every matched title/abstract group:

1. If it has secondary expressions, search combined title + abstract.
2. Reject that group when none match.
3. Another matched group can still accept the paper.
4. Apply global identity deduplication only after at least one group survives.

Existing expression semantics must be preserved:

- `image`, `video`, `graph`, `camera`: word-boundary prefix matches.
- `3D`: guarded `3D` / `3-D`, avoiding embedded alphanumeric false positives.
- Other terms such as `point`: substring matching.

## Year, Cache and Identity

Default year window: `[current_year - 3, current_year + 1]`.

`--all_years` disables the window and skips batch translation; abstracts, related-code processing and tag detection still apply.

Old DBLP cache keys are the reported baseline. New keys use `papervault:<VENUE>`. Index all old and new papers by:

- normalized title (Unicode/case/hyphen/whitespace/trailing-period insensitive with controlled LaTeX superscript/subscript expansion, while preserving semantic punctuation and word boundaries),
- normalized stable URL (DOI canonicalization, OpenReview forum/pdf ID unification and HTTP/HTTPS equivalence),
- lowercase DOI.

Update identity sets during scanning for global cross-rule and cross-venue deduplication. Do not use exact-title-only comparison, and do not remove semantic punctuation or word boundaries: `C++` / `C#` and `A B` / `AB` must remain distinct.

A separate cached-paper lookup retains record references. Stable URL/DOI matches take precedence and may cross publication-year boundaries. Title-only fallback requires a compatible year and exactly one candidate; ambiguous matches are skipped with a warning. Cached records are enriched independently of keyword and secondary-keyword matches, and empty `abstract`, `related_code` and `doi` fields are updated without overwriting non-empty values. Metadata-only changes save the cache without creating an Issue.

Paper dicts retain existing fields plus `source`, `source_conf`, `matched_fields`, `matched_keywords`; old records need no migration. `primary_only` remains a compatibility no-op because all rules run locally in one pass.

## Code, Translation and Tags

- Main collection does not call external abstract APIs.
- `fetch_related_code_for_papers()` fills missing links from abstracts; direct PaperVault code links take precedence. Empty code and DOI fields can be enriched even when the source abstract is empty.
- `detect_paper_tags_for_papers()` populates missing `tags` from title, abstract and venue. Cached papers whose abstracts were newly filled are force-refreshed so new evidence is reflected.
- Supported tags: `medi.`, `nat.`, `rs.`, `pc.`, `data.`, `dep.`, `oth.`.
- `translate_abstracts_for_papers()` fills missing `abstract_cn` with Qwen-MT-plus. New and cached papers inside the year window are queued so later runs retry missing or failed translations.
- Missing keys and translation failures do not block collection and leave entries eligible for later runs.

When tag rules change, run `scripts/fetch_tags.py --force` deliberately and review the resulting diff.

## Issues and Archive

`get_topic_short_name` and venue display maps accept old DBLP and new `papervault:` topics. Issue bodies contain per-venue linked counts, not titles. Preserve template length checks, compact fallback and the environment variables `MSG`, `ISSUE_NOTICE`, `CACHE_URL`, `IR_PAPERS_URL`, `ISSUE_TITLE_TOPICS`.

`convert_cache_to_md.py` renders historical and PaperVault entries with PUB/CODE links and tags. Preserve mappings for stopped venues so historical entries remain visible.

## Workflows

`watch.yml` is one workflow whose identity is its file path; the top-level `name` is a display label. The PaperVault migration replaced that file in place, preserving its run history and triggers. No second scheduled watcher is used because parallel files would duplicate scans, cache writes and Issues.

All paper-data workflows share `${{ github.repository }}-paper-data-write` with `cancel-in-progress: false`, serializing scheduled, push, all-years, abstract and DOI writes. They use repository-local Git configuration and `git pull --rebase` plus a normal push; force pushes are not used.

- `watch.yml`: Scheduled/push/manual PaperVault collection, tag/code/translation processing, archive regeneration, cache commit and Issue creation. It has `contents: write` and `issues: write`. A missing `DASHSCOPE_API_KEY` produces a warning and only skips translation.
- `fetch-all-years.yml`: Manual all-years collection with optional Issue creation and the same write permissions.
- `backfill-abstracts.yml`: Manual PaperVault backfill, code/tag processing and translation with `contents: write` and a 300-minute timeout.
- `backfill-dois.yml`: Optional DOI maintenance with `contents: write`.

Watch and all-years jobs create or update the Issue before pushing data, using `update_existing: true` and `search_existing: open`. Issue failure stops the push so notification is retried. Push failure can be rerun without duplicating an open Issue; archive links point to new content after the push completes.

Abstract backfill uses the same stable-ID precedence and unique, year-compatible title fallback as the main runner. Abstract, code-link and DOI fields are filled independently without overwriting existing values, followed by code extraction, tag detection/refresh and translation. It resolves PaperVault only for metadata targets and writes only when fields change.

## Local Verification

```bash
source F:/Miniforge3/etc/profile.d/conda.sh && conda activate llm
cd src
python main.py run --env=dev --dry_run
```

For local data:

```bash
PAPERVAULT_CACHE_PATH=D:/git/youngfish/PaperVault/cache/cache.jsonl.gz python main.py run --env=dev --dry_run
```

Dry-run performs real scanning, secondary filtering, deduplication and Issue rendering without cache writes, translation calls or `GITHUB_ENV` writes. Normal dev runs write the cache.

The project has no persistent test suite. Use inline assertions for matching/secondary/tag/identity rules, temporary miniature JSONL caches for write-path tests, compile/YAML checks and real dry-runs. Always inspect pure-abstract samples when broadening rules.

## Maintenance Notes

### Add a venue

1. Confirm it exists in PaperVault and add its series code to `venues`.
2. Update Issue and archive aliases if needed.
3. Update README supported venues and this guide when coverage changes.
4. Dry-run and inspect venue counts.

### Tune keywords

1. Use broad stems primarily for titles and specific phrases for abstracts.
2. Add `secondary_keywords` for a noisy exact group, including title and abstract variants separately.
3. Assert matching behavior and run real dry-runs.
4. Review abstract-only titles for topical relevance.

### Reset cache

Deleting `cached/dblp.yaml` makes all matches new and can cause large translation/notification batches. Prefer targeted changes and dry-run first.
