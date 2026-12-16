# arknights-all-story

[中文](#中文) · [English](#english)

<a name="中文"></a>
## 中文

**明日方舟全量资料检索 skill**——可安装到任意支持 Agent Skills 规范的 agent（DeepSeek Harness / Claude Code / Codex CLI 等）。装好即可问，**无需联网、无需自己准备语料、无需构建**。

| 覆盖 | 内容 | 回答什么 |
|---|---|---|
| 剧情文本 | 主线 18 章 + 全部活动支线（1700+ 篇 / 780 万字） | 某时某地**发生了什么**、角色原话 |
| 干员档案 | 470+ 名干员：档案资料 / 六维 / 临床诊断 / 语音 / 模组 / 密录 | 某人**是谁**：出身、种族、生日、感染、生平 |
| 泰拉大典 | 地理 / 组织 / 角色 / 概念 + **泰拉年表**（900+ 带出处事件） | 世界**怎么运作**、官方纪元时间线 |

13 条查询命令：`arcs / toc / show / search / who / head`（剧情）、`op / ops / opsearch`（干员）、`wiki / wikis / wikisearch / timeline`（大典与年表）。中文检索带**整词匹配**（`timeline 多利` 不会误命中"维多利亚"），并内置闪回章识别、档案与剧情状态区分等防写崩规则。

### 安装

```bash
git clone https://github.com/moonlight3323/arknights-all-story.git
cd arknights-all-story
python scripts/install.py            # 交互式选安装位置（dsh / claude / codex / project / 自定义）
```

就这一步。装好后直接问：

- 「霜星是哪一章死的，临死前说了什么」
- 「拉普兰德为什么执着于德克萨斯」
- 「艾雅法拉的父母什么时候去世的」
- 「乌萨斯有哪些六星近卫」

### 它怎么做到开箱即用

skill 内置了三套语料（`corpora.zip`，约 18 MB）与预构建索引（`data/`、`references/`）。**首次查询时自动把语料解压到 `corpora/`**（skill 目录不可写则落到 `~/.cache/arknights-all-story/`），之后所有查询直接检索本地原文。首次会慢几秒，之后很快。

### 目录结构

```
SKILL.md                技能入口（模型读取的指令）
scripts/
  ark_lookup.py         查询器（13 条子命令）
  build_index.py        剧情索引构建（换新语料时用）
  build_operator_index.py
  build_terra_index.py
  install.py            安装器
  validate_skill.py     自检（结构 / 一致性 / 冒烟 / 整词匹配回归）
  skeleton.py           章节骨架提取（写作辅助）
references/             9 份自动生成 + 2 份手写速查
data/                   预构建索引（catalog / operators / terra / chronology / lex_*）
corpora.zip             内置三套语料（首次调用自动解压）
docs/DATA.md            语料说明 / 升级方法 / 自建语料格式
```

### 版权说明 / License

- **代码与文档**以 [MIT](LICENSE) 发布。
- 内置的 `corpora.zip` 是 PRTS wiki 抓取稿（明日方舟剧情文本、干员档案、泰拉大典），版权归 © Hypergryph / 鹰角网络 所有，仅供学习与个人同人创作参考；如需公开再分发请自行评估并遵循官方与 PRTS 的条款。
- 明日方舟（Arknights）© Hypergryph / Yostar。

<a name="english"></a>
## English

**Arknights full-lore retrieval skill** for any Agent Skills host (DeepSeek Harness / Claude Code / Codex CLI...). Works offline, **out of the box** — no setup, no API keys, no corpus hunting.

- **Story** (18 main chapters + all events), **Operator records** (470+ operators), **Terra lore** (worldbook + official chronology with 900+ sourced events).
- 13 commands with whole-word CJK matching and anti-canon-mistake rules (flashback detection, archive-vs-story timeline, etc.).

```bash
python scripts/install.py        # pick target: dsh | claude | codex | project | <dir>
```

The skill ships prebuilt indexes plus `corpora.zip` (the three corpora, ~18 MB). The first query auto-extracts it into `corpora/` (or `~/.cache/arknights-all-story/` if the skill dir is read-only). Then everything searches local text directly.

**License**: code & docs MIT. Bundled corpora are PRTS wiki scrapes of Arknights content © Hypergryph / Yostar, provided for personal / fan-work reference only.
