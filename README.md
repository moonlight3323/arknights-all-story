# arknights-all-story

[中文](#中文) · [English](#english)

<a name="中文"></a>
## 中文

**明日方舟全量资料检索 skill**——一个可安装到任意支持 Agent Skills 规范的 agent（DeepSeek Harness / Claude Code / Codex CLI 等）的技能包。它不联网、不调用 API：把本地三套官方文本建成索引，让你**基于原文**回答方舟剧情与设定问题，每条结论都带可回溯的文件出处。

| 覆盖 | 内容 | 回答什么 |
|---|---|---|
| 剧情文本 | 主线 18 章 + 全部活动支线（1700+ 篇） | 某时某地**发生了什么**、角色原话 |
| 干员档案 | 470+ 名干员：档案资料 / 六维 / 临床诊断 / 语音 / 模组 / 密录 | 某人**是谁**：出身、种族、生日、感染、生平 |
| 泰拉大典 | 地理 / 组织 / 角色 / 概念 + **泰拉年表**（900+ 带出处事件） | 世界**怎么运作**、官方纪元时间线 |

13 条查询命令：`arcs / toc / show / search / who / head`（剧情）、`op / ops / opsearch`（干员）、`wiki / wikis / wikisearch / timeline`（大典与年表）。中文检索带**整词匹配**（`timeline 多利` 不会误命中"维多利亚"），并内置闪回章识别、档案与剧情状态区分等防写崩规则。

### 安装

```bash
git clone https://github.com/<you>/arknights-all-story.git
cd arknights-all-story
python scripts/install.py --target dsh          # 或 claude / codex / project / 自定义目录
```

### 准备语料并构建索引

本仓库**不含**任何游戏文本（版权原因，见下）。你需要在本地准备三套语料（均为 PRTS wiki 的抓取稿，目录名可带版本号），然后构建索引：

```bash
# 任选一个 skill 安装位置，<SKILL_DIR> 即安装目录
cd <SKILL_DIR>/arknights-all-story        # 或 --with-data 安装时省略此步

python scripts/build_index.py          --root "<剧情文本目录>" --skill .
python scripts/build_operator_index.py --root "<干员档案目录>" --skill .
python scripts/build_terra_index.py    --root "<泰拉大典目录>" --skill .
python scripts/validate_skill.py
```

脚本会自动发现语料（按目录名前缀 `明日方舟剧情文本` / `干员档案` / `泰拉大典` 扫描常见位置，含 `D:\xiaoshuo`、`~`、`~/Documents` 等），也可以用 `--root` 显式指定。游戏更新后重跑对应 build 脚本即可，**不需要改代码**。语料获取方式见 [docs/DATA.md](docs/DATA.md)。

### 目录结构

```
SKILL.md                技能入口（模型读取的指令）
scripts/
  ark_lookup.py         查询器（13 条子命令）
  build_index.py        剧情索引构建
  build_operator_index.py
  build_terra_index.py
  install.py            安装器
  validate_skill.py     自检（结构 / 一致性 / 冒烟 / 整词匹配回归）
  skeleton.py           章节骨架提取（写作辅助）
references/             仅 05 脉络速览为手写随仓库分发，其余为构建产物
docs/DATA.md            语料获取与构建说明
```

### 版权说明 / License

- 本仓库的**代码与文档**以 [MIT](LICENSE) 发布。
- **不包含**任何明日方舟游戏文本、干员档案原文或 wiki 抓取数据。安装后由构建脚本在本地从你自己的语料生成 `data/` 与大部分 `references/`，生成物仅限个人使用，请勿再分发。
- 明日方舟（Arknights）版权归 © Hypergryph / 鹰角网络 所有；PRTS wiki 内容遵循其站点声明。

<a name="english"></a>
## English

**Arknights full-lore retrieval skill** — an installable Agent Skill (works with DeepSeek Harness / Claude Code / Codex CLI, etc.). Fully offline: it indexes three sets of official Arknights texts from your local disk and answers lore questions **from the source text**, always citing file-level provenance.

- **Story** (18 main chapters + all events), **Operator records** (470+ operators), **Terra lore** (worldbook + official chronology with 900+ sourced events).
- 13 commands (`arcs/toc/show/search/who/head`, `op/ops/opsearch`, `wiki/wikis/wikisearch/timeline`) with whole-word CJK matching and anti-canon-mistake rules (flashback detection, archive-vs-story timeline, etc.).

```bash
python scripts/install.py --target dsh      # dsh | claude | codex | project | <dir>
python scripts/build_index.py          --root "<story-corpus>" --skill <skill-dir>
python scripts/build_operator_index.py --root "<operator-records>" --skill <skill-dir>
python scripts/build_terra_index.py    --root "<terra-lore>" --skill <skill-dir>
python scripts/validate_skill.py
```

The repo ships **no game text**. You point the build scripts at your own local scrape of the PRTS wiki corpora (see [docs/DATA.md](docs/DATA.md)); generated `data/` and most `references/` are for personal use only. Code & docs: MIT. Arknights © Hypergryph / Yostar.
