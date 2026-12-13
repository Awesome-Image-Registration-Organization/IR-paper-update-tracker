# PaperVault 图像配准检索关键词说明

## 检索模型

Tracker 流式扫描 PaperVault，分别执行标题和摘要检索。每个命中的关键词组独立执行 IR 二次关键词过滤，随后按规范化标题、URL、DOI 全局去重。

文本统一进行 Unicode 规范化、大小写折叠、标点/连字符归一化和分词。

### 标题规则

- `|`：OR。
- 空格：AND。
- 每个词项前缀匹配标题中的任意单词。
- 不要求词项相邻或按配置顺序出现。

示例：`registra` 匹配 `registration`；`image match` 匹配 `image matching`；`image match|feature match` 的两个分支独立取 OR。

### 摘要规则

- `|`：OR。
- 词项必须按顺序连续出现并遵循词边界。
- 最后一个词项允许词形前缀扩展。
- 摘要不采用标题的“任意位置 AND”规则。

摘要中出现一个技术词，不代表论文主题属于配准。因此摘要通道只保留足够具体的领域短语。

## 当前标题关键词

```yaml
title_keywords:
  - registra
  - image match|feature match|keypoint match|graph match|stereo match
  - optical flow|scene flow
  - stitch|panorama|mosaic
  - ICP
  - iterative closest
  - atlas construction
  - motion correction
  - deformation field
```

覆盖方向：

- 图像、可变形、点云等配准；
- 图像/特征/关键点/图/立体匹配；
- 光流与场景流；
- 图像拼接、全景和镶嵌；
- ICP 与迭代最近点；
- 图谱构建、运动校正和变形场。

其中 `stitch|panorama|mosaic` 配置了二次关键词，要求标题或摘要还包含 `image`、`video`、`graph`、`point`、`camera` 或 `3D` 证据，以排除文本拼接、LLM layer stitching 等无关含义。

## 当前摘要关键词

```yaml
abstract_keywords:
  - image registration
  - deformable registration
  - point cloud registration
  - 3D registration
  - mesh registration
  - surface registration
  - image stitch|video stitch|panorama stitch
  - iterative closest point
  - atlas construction
  - motion correction
```

这些短语用于发现标题使用方法名或上位任务名、但摘要明确涉及配准的论文。例如：

- 标题只写对应关系、姿态估计或几何优化，摘要说明用于 point cloud registration；
- 标题写医学重建，摘要明确包含 motion correction；
- 标题写多图融合，摘要明确包含 image registration；
- 标题写全景生成，摘要明确包含 image stitching。

## 为什么不直接复用全部标题词组

对近三年及未来一年真实数据 dry-run 时，直接复用产生了大量噪声：

- `optical flow|scene flow`：视频生成、目标跟踪、动作识别、动态 NeRF/Gaussian Splatting 等论文常把光流作为中间监督或时序先验。
- `deformation field`：动态人体、 avatar、视频编辑和通用非刚性重建经常使用该词，但不一定研究配准。
- `image/feature/keypoint/graph/stereo match`：分类、分割、聚类、蒸馏、检索和定理证明等论文可能只做一般特征匹配或图匹配。

因此这三组保留为标题规则，摘要不单独触发。收紧后，摘要通道仍保留配准、点云对应、ICP、医学运动校正和拼接等扩展结果，同时显著降低跨领域噪声。

## 二次过滤的组别语义

如果论文同时命中多个关键词组：

1. 每组单独检查自己的 `secondary_keywords`。
2. 某组未通过，只排除该组的命中证据。
3. 另一组通过时，论文仍可入选。
4. 至少一组通过后才进行全局去重。

新增摘要关键词组时，如与标题组含义相同但字符串不同，需要分别配置二次关键词。例如标题 `stitch|panorama|mosaic` 和摘要 `image stitch|video stitch|panorama stitch` 是不同键。

## 调整后的验证

```bash
cd src
PAPERVAULT_CACHE_PATH=D:/git/youngfish/PaperVault/cache/cache.jsonl.gz \
  python main.py run --env=dev --dry_run
```

检查：

- `secondary_filtered` 是否排除了预期的无关词义；
- 各 venue 的 `title-only` / `abstract-only` / `both`；
- 纯摘要命中是否真正涉及配准或本项目既有匹配/拼接范围；
- 新增规则是否导致翻译和 Issue 数量异常增长。
