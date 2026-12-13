from fire import Fire
from loguru import logger
import datetime
import os
from pathlib import Path

import yaml

from papervault import (
    add_identities,
    build_cached_paper_index,
    build_identity_index,
    clean_value,
    convert_record,
    enrich_cached_paper,
    find_cached_papers,
    KeywordMatcher,
    is_known_paper,
    iter_records,
    resolve_cache_path,
)
from utils import (
    init,
    get_topic_short_name,
    format_title_topics,
    translate_abstracts_for_papers,
    filter_items_by_secondary_keywords,
    fetch_related_code_for_papers,
    detect_paper_tags_for_papers,
    build_issue_message,
    write_github_env,
)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


class Scaffold:
    def run(
        self,
        env: str = "dev",
        cfg: str | None = None,
        all_years: bool = False,
        primary_only: bool = False,
        dry_run: bool = False,
    ):
        project_root = Path(__file__).resolve().parent.parent
        cfg_path = cfg if cfg is not None else str(project_root / "config.yaml")
        init(cfg_path=cfg_path)
        with open(cfg_path, "r", encoding="utf-8") as handle:
            raw_cfg = yaml.safe_load(handle) or {}
        pv_cfg = raw_cfg.get("papervault", {})
        venues = pv_cfg.get("venues", [])
        title_keywords = pv_cfg.get("title_keywords", [])
        abstract_keywords = pv_cfg.get("abstract_keywords", [])
        secondary_keywords_map = pv_cfg.get("secondary_keywords", {})
        if not venues or not isinstance(venues, list):
            raise ValueError("papervault.venues must contain at least one venue")
        if not title_keywords and not abstract_keywords:
            raise ValueError("Configure at least one PaperVault title or abstract keyword")
        if primary_only:
            logger.info("primary_only is deprecated for PaperVault; all local rules are evaluated in one pass")

        logger.info(
            f"running with env: {env}, all_years: {all_years}, dry_run: {dry_run}, "
            f"venues: {len(venues)}, title rules: {len(title_keywords)}, abstract rules: {len(abstract_keywords)}"
        )
        source_path = resolve_cache_path(pv_cfg, project_root)
        matcher = KeywordMatcher(title_keywords, abstract_keywords)
        cache_path = project_root / "cached" / "dblp.yaml"
        if cache_path.exists():
            with open(cache_path, "r", encoding="utf-8") as handle:
                cache = yaml.safe_load(handle) or {}
        else:
            cache = {}
        cached_papers = [
            paper for papers in cache.values() if isinstance(papers, list) for paper in papers
        ]
        identities = build_identity_index(cached_papers)
        cached_index = build_cached_paper_index(cached_papers)

        current_year = datetime.datetime.now().year
        min_year = None if all_years else current_year - 3
        max_year = None if all_years else current_year + 1
        new_items_by_venue = {venue: [] for venue in venues}
        stats = {
            "candidates": 0,
            "title_hits": 0,
            "abstract_hits": 0,
            "secondary_filtered": 0,
            "duplicates": 0,
        }

        enriched_cached = {}
        abstract_refreshed_ids = set()
        for venue, year, record in iter_records(source_path, venues, min_year, max_year):
            stats["candidates"] += 1
            title = str(record.get("paper_name") or "").strip()
            abstract = str(record.get("paper_abstract") or "").strip()
            matches = matcher.match(title, abstract)
            paper = None
            cached_matches = []
            if matches:
                fields = {field for field, _ in matches}
                if "title" in fields:
                    stats["title_hits"] += 1
                if "abstract" in fields:
                    stats["abstract_hits"] += 1
                paper = convert_record(venue, year, record)
                cached_matches = find_cached_papers(cached_index, paper)
            else:
                identity = {"title": title, "ee": record.get("paper_url"), "doi": ""}
                cached_matches = find_cached_papers(cached_index, identity)
                if cached_matches:
                    paper = convert_record(venue, year, record)

            if cached_matches:
                stats["duplicates"] += 1
                for cached in cached_matches:
                    changed = enrich_cached_paper(cached, paper)
                    if changed:
                        enriched_cached[id(cached)] = cached
                        if "abstract" in changed:
                            abstract_refreshed_ids.add(id(cached))
                        logger.debug(f"Enriched cached paper {cached.get('title', '')}: {', '.join(changed)}")
                continue
            if not matches or not paper["title"]:
                continue

            accepted_matches = []
            for field, group in matches:
                secondary_keywords = secondary_keywords_map.get(group, [])
                if secondary_keywords and not filter_items_by_secondary_keywords([paper], secondary_keywords):
                    continue
                accepted_matches.append((field, group))
            if not accepted_matches:
                stats["secondary_filtered"] += 1
                continue
            if is_known_paper(identities, paper):
                stats["duplicates"] += 1
                continue
            paper["matched_fields"] = sorted({field for field, _ in accepted_matches})
            paper["matched_keywords"] = [f"{field}:{group}" for field, group in accepted_matches]
            new_items_by_venue[venue].append(paper)
            add_identities(identities, paper)

        new_items_by_venue = {
            venue: items for venue, items in new_items_by_venue.items() if items
        }
        new_items = [paper for items in new_items_by_venue.values() for paper in items]
        new_papers_by_topic = [
            (f"papervault:{venue}", items) for venue, items in new_items_by_venue.items()
        ]
        active_topics = [get_topic_short_name(topic) for topic, _ in new_papers_by_topic]

        for venue, items in new_items_by_venue.items():
            title_only = sum(item["matched_fields"] == ["title"] for item in items)
            abstract_only = sum(item["matched_fields"] == ["abstract"] for item in items)
            logger.info(
                f"{venue}: +{len(items)} (title-only={title_only}, abstract-only={abstract_only}, both={len(items) - title_only - abstract_only})"
            )
            if dry_run:
                for item in items:
                    logger.debug(f"  {item['year']} {item['title']} [{', '.join(item['matched_keywords'])}]")
        logger.info(
            f"PaperVault scan done: candidates={stats['candidates']}, title_hits={stats['title_hits']}, "
            f"abstract_hits={stats['abstract_hits']}, secondary_filtered={stats['secondary_filtered']}, "
            f"duplicates={stats['duplicates']}, enriched_cached={len(enriched_cached)}, new={len(new_items)}"
        )

        tagged_count = 0
        if not dry_run:
            if new_items:
                fetch_related_code_for_papers(new_items)
                detect_paper_tags_for_papers(new_items)
            refresh_tags = [
                paper for paper_id, paper in enriched_cached.items()
                if paper_id in abstract_refreshed_ids
            ]
            if refresh_tags:
                previous_tags = {id(paper): list(paper.get("tags") or []) for paper in refresh_tags}
                detect_paper_tags_for_papers(refresh_tags, force=True)
                tagged_count = sum(
                    list(paper.get("tags") or []) != previous_tags[id(paper)]
                    for paper in refresh_tags
                )

        translation_targets = []
        if not all_years:
            translation_targets.extend(
                paper for paper in new_items
                if clean_value(paper.get("abstract")) and not clean_value(paper.get("abstract_cn"))
            )
            for paper in cached_papers:
                try:
                    year = int(paper.get("year", ""))
                except (TypeError, ValueError):
                    continue
                if not (min_year <= year <= max_year):
                    continue
                if clean_value(paper.get("abstract")) and not clean_value(paper.get("abstract_cn")):
                    translation_targets.append(paper)

        translated_count = 0
        logger.info(f"Translation queue: {len(translation_targets)} papers")
        if translation_targets and not dry_run:
            previous = {id(paper): clean_value(paper.get("abstract_cn")) for paper in translation_targets}
            translate_abstracts_for_papers(
                translation_targets,
                api_key=os.getenv("DASHSCOPE_API_KEY", ""),
                sleep_sec=0.5,
                max_retries=3,
            )
            translated_count = sum(
                bool(clean_value(paper.get("abstract_cn")))
                and clean_value(paper.get("abstract_cn")) != previous[id(paper)]
                for paper in translation_targets
            )

        if (new_items or enriched_cached or translated_count or tagged_count) and not dry_run:
            for topic, items in new_papers_by_topic:
                cache.setdefault(topic, []).extend(items)
            with open(cache_path, "w", encoding="utf-8") as handle:
                yaml.safe_dump(cache, handle, sort_keys=False, indent=2, allow_unicode=True)
            logger.info(
                f"Cache saved: {cache_path} "
                f"(new={len(new_items)}, enriched={len(enriched_cached)}, "
                f"translated={translated_count}, tags_updated={tagged_count})"
            )

        if new_items:
            template = (project_root / ".github" / "issue-template.md").read_text(encoding="utf-8")
            repository = os.getenv(
                "GITHUB_REPOSITORY", "Awesome-Image-Registration-Organization/IR-paper-update-tracker"
            )
            github_server = os.getenv("GITHUB_SERVER_URL", "https://github.com")
            ir_papers_url = f"{github_server}/{repository}/blob/main/IR-Papers.md"
            cache_url = f"{github_server}/{repository}/blob/main/cached/dblp.yaml"
            msg, issue_notice = build_issue_message(
                new_papers_by_topic, template, ir_papers_url, cache_url
            )
            logger.info(f"Issue message generated: {len(msg)} chars\n{msg}")
            if env == "prod" and not dry_run:
                write_github_env(os.getenv("GITHUB_ENV"), {
                    "MSG": msg,
                    "ISSUE_NOTICE": issue_notice,
                    "CACHE_URL": cache_url,
                    "IR_PAPERS_URL": ir_papers_url,
                    "ISSUE_TITLE_TOPICS": format_title_topics(active_topics),
                })


if __name__ == "__main__":
    Fire(Scaffold)
