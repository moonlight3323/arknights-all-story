# 语料获取与构建（DATA.md）

本 skill 的查询能力来自三套**本地语料**。仓库不附带语料，你需要自行准备，然后跑一次构建。

## 需要什么

| 语料 | 建议目录名 | 内容 |
|---|---|---|
| 剧情文本 | `明日方舟剧情文本-更新至<版本>` | 主线 + 活动支线的关卡剧本（`角色：台词` 纯文本，带 PRTS 来源头） |
| 干员档案 | `干员档案` | 按 `职业/星级/代号.txt` 组织的干员档案全文 |
| 泰拉大典 | `泰拉大典` | PRTS 泰拉大典条目（地理/组织/角色/百科）+ 泰拉年表 |

目录名可以带任何后缀（版本号等）；**前缀必须一致**，脚本靠前缀发现语料。

## 从哪里来

社区惯例是把 PRTS wiki（https://prts.wiki ）的剧情与档案页抓取为纯文本。获取途径（任选）：

1. **自己抓取**：用任意 wiki 爬虫按 PRTS 的页面结构抓取，文本保存为 UTF-8 `.txt`，每篇头部建议保留：
   ```
   # <分组>/<章节>/<关卡名>
   # 来源 https://prts.wiki/w/<页面名>
   # 抓取 <ISO 时间戳>
   ```
   本 skill 的解析器兼容此格式（`# 来源`/`# 抓取` 头会被自动跳过）。
2. **社区抓取包**：向同好群组索取他人整理的文本包（注意核对完整性）。

> 请遵守 PRTS wiki 的站点条款与机器人政策，控制抓取频率；游戏文本版权归 © Hypergryph / 鹰角网络 所有，构建产物仅限个人使用。

## 放在哪里

默认扫描位置（改语料位置也行，构建时 `--root` 显式指定即可）：

- `D:\xiaoshuo\`、`C:\xiaoshuo\`
- `~`（用户主目录）、`~/Documents`、`~/Downloads`

## 构建

```bash
cd <SKILL_DIR>

python scripts/build_index.py          --root "<剧情文本目录>" --skill .
python scripts/build_operator_index.py --root "<干员档案目录>" --skill .
python scripts/build_terra_index.py    --root "<泰拉大典目录>" --skill .
python scripts/validate_skill.py
```

构建产物（都在 skill 目录内，`.gitignore` 已排除）：

```
corpus.json / operators.json / terra.json    语料根路径与规模（绝对路径，勿分享）
data/catalog.json                            1767 篇剧情元数据
data/operators.json                          473 名干员结构化档案
data/terra.json / data/chronology.json       大典条目 + 年表事件
data/lex_*.json                              实体名词典（整词匹配用）
references/01~04, 06, 08, 09                 自动生成的速查索引
```

`references/05-剧情脉络速览.md` 是唯一随仓库分发的手写文档，构建不会覆盖它；`07-干员统计速查.md` 与其余 01~04、06、08、09 一样由 `build_operator_index.py` 生成。

## 验证

```bash
python scripts/validate_skill.py
```

依次检查：结构 → 三套语料的文件数/条目数一致性 → 13 条命令冒烟 → 整词匹配回归（`timeline 多利` 不得误命中"维多利亚"）。

## 更新流程

游戏更新出新剧情/新干员后：

1. 把新语料放入默认扫描位置（或更新旧目录内容）；
2. 重跑对应 build 脚本（剧情只跑 `build_index.py`，全部更新就三个都跑）；
3. 跑 `validate_skill.py` 确认。

**换版本目录名不用改任何代码**——脚本按前缀 + 修改时间挑最新。
