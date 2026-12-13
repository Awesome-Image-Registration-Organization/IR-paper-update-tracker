# IR-paper-update-tracker

This project is a part of [Awesome Image Registration](https://github.com/Awesome-Image-Registration-Organization/awesome-image-registration).

An automated paper tracking bot for **Image Registration** research. It reads the [PaperVault dataset](https://huggingface.co/datasets/youngfish42/PaperVault), filters papers by venue, year, title and abstract, and opens GitHub Issues for newly discovered papers.

## Features

- **PaperVault metadata**: Uses one JSONL.gz dataset for titles, authors, publication links, abstracts and code repositories.
- **Title + abstract search**: Title rules use word-prefix combinations; abstract rules use stricter contiguous domain phrases.
- **Secondary Keyword Filtering**: Broad keyword groups can require additional image/video/graph/point/camera/3D evidence in the title or abstract.
- **Safe source migration**: Existing `cached/dblp.yaml` entries remain the reported-paper baseline, with normalized title, URL and DOI deduplication.
- **Year-Based Filtering**: Tracks the last 3 years and the next 1 year by default.
- **Auto-Notification**: Creates per-venue GitHub Issue summaries with links to `IR-Papers.md`.
- **Automatic Chinese Translation**: Translates new and cached PaperVault abstracts with Qwen-MT-plus; missing translations are retried on later runs.
- **Automatic Related Code Extraction**: Uses `paper_code`, supplements it from abstracts, and synchronizes empty cached fields when PaperVault adds metadata.
- **Automatic Tag Detection**: Assigns `medi.`, `nat.`, `rs.`, `pc.`, `data.`, `dep.` and `oth.` tags from title and abstract evidence, refreshing them when a cached abstract arrives.

## Configuration

```yaml
papervault:
  dataset: youngfish42/PaperVault
  filename: cache/cache.jsonl.gz
  venues: [IJCAI, CVPR, MICCAI]
  title_keywords:
    - registra
    - optical flow|scene flow
  abstract_keywords:
    - image registration
    - deformable registration
  secondary_keywords:
    stitch|panorama|mosaic: [image, video, graph, point, camera, 3D]
```

Within a title keyword group, `|` means OR and spaces mean AND; tokens may appear anywhere and use word-prefix matching. Abstract groups require ordered, contiguous phrases with word boundaries. Each matched group is checked independently against its optional secondary keywords before global deduplication.

Set `PAPERVAULT_CACHE_PATH` to use an existing local `cache.jsonl.gz`, or `PAPERVAULT_OFFLINE=1` to reuse the tracker download without refreshing it. `HF_TOKEN` is optional for this public dataset.

## Local Run

```bash
pip install -r requirements.txt
cd src
python main.py run --env=dev --dry_run  # real scan; no cache, translation or GITHUB_ENV writes
python main.py run --env=dev            # update the cache
```

## Supported Conferences & Journals

**AI & Machine Learning** — IJCAI, AAAI, AISTATS, ALT, AI, NeurIPS, ICML, ICLR, COLT, UAI, Machine Learning, JMLR, IEEE TPAMI

**Data Mining, Information Retrieval & Web** — KDD, WSDM, SIGIR, WWW

**Computer Vision & Multimedia** — CVPR, ICCV, ECCV, ACM MM, IJCV

**Medical Imaging** — MICCAI

**Natural Language Processing** — ACL, NAACL, EMNLP, COLING

**Security & Privacy** — IEEE S&P, CCS, USENIX Security, NDSS

**Systems, Architecture & Databases** — OSDI, SOSP, ISCA, MLSys, EuroSys, SIGMOD, ICDE, VLDB, ACM TOCS, ACM TOS

**Networking** — SIGCOMM, INFOCOM, MobiCom, NSDI

**Other Related Venues** — DAC, IEEE TPDS, IEEE TCAD, IEEE TC, ICSE, FOCS, STOC

PaperVault currently provides MICCAI but not MIA, TMI, IPMI or JBHI, so those four series are not part of new monitoring. Their historical cached papers remain in the archive. Coverage is otherwise determined by the configured PaperVault series and available editions.

## Notifications and Technical Details

Watch [Awesome Image Registration](https://github.com/Awesome-Image-Registration-Organization/awesome-image-registration) for project updates, or watch this repository's automatically created Issues for paper updates. See [TECHNICAL.md](TECHNICAL.md) for deployment, cache, backfill and workflow details.

---

# IR-paper-update-tracker（中文版）

本项目是 [Awesome Image Registration](https://github.com/Awesome-Image-Registration-Organization/awesome-image-registration) 的配套项目，面向**图像配准**研究自动追踪论文。程序读取 [PaperVault 数据集](https://huggingface.co/datasets/youngfish42/PaperVault)，按刊物、年份、标题和摘要筛选论文，并通过 GitHub Issue 通知新增结果。

## 功能特性

- **统一元数据**：从一个 JSONL.gz 文件获取标题、作者、论文链接、英文摘要和代码仓库。
- **标题与摘要双通道检索**：标题使用词根组合规则，摘要使用更严格的连续领域短语。
- **二次关键词过滤**：宽泛关键词组可要求标题或摘要进一步包含图像、视频、图、点云、相机或 3D 证据。
- **平滑迁移**：旧 `cached/dblp.yaml` 继续作为已播报基线，通过规范化标题、URL 和 DOI 防止重复通知。
- **年份过滤**：默认追踪近三年及未来一年。
- **自动通知**：按刊物生成 GitHub Issue 计数摘要，并链接到 `IR-Papers.md`。
- **自动中文翻译**：使用 Qwen-MT-plus 翻译新增及缓存论文的 PaperVault 摘要，后续运行会重试缺失翻译。
- **自动代码链接**：优先读取 `paper_code`，从摘要补充 GitHub 链接，并在 PaperVault 后续补充元数据时同步空缓存字段。
- **自动标签检测**：根据标题和摘要标注 `medi.`、`nat.`、`rs.`、`pc.`、`data.`、`dep.`、`oth.`，缓存摘要后补时重新检测标签。

## 配置与运行

标题规则中，`|` 表示 OR，空格表示 AND，词项可出现在标题任意位置并按单词前缀匹配。摘要规则要求词项按顺序连续出现并遵循词边界。每个命中关键词组独立执行二次过滤，最后全局去重。

```bash
pip install -r requirements.txt
cd src
python main.py run --env=dev --dry_run  # 真实扫描，不写缓存、不翻译、不写 GITHUB_ENV
python main.py run --env=dev            # 更新缓存
```

可通过 `PAPERVAULT_CACHE_PATH` 指定本地 `cache.jsonl.gz`，通过 `PAPERVAULT_OFFLINE=1` 禁止刷新并使用已下载文件。公开数据集无需 `HF_TOKEN`。

PaperVault 当前提供 MICCAI，但未收录 MIA、TMI、IPMI、JBHI，因此新监控不包含这四个系列，其历史论文仍保留在归档中。其余范围由配置和数据集实际届次决定。部署、缓存、回填与工作流说明见 [TECHNICAL.md](TECHNICAL.md)。
