# 语料说明（DATA.md）

**默认情况下你不需要读这份文档。** skill 自带语料与索引，装好即可查询：
`corpora.zip` 会在第一次调用查询器时自动解压成 `corpora/`。

本文档给需要「升级语料」或「换自己的语料」的人看。

## 内置的三套语料

`corpora.zip` 解压后结构：

```
corpora/
  明日方舟剧情文本-更新至<版本>/   剧情剧本（角色：台词）
  干员档案/                       按 职业/星级/代号.txt 组织
  泰拉大典/                       地理/组织/角色/百科 + 泰拉年表.txt
```

- 目录名可以带任何后缀（版本号等）；脚本按前缀 `明日方舟剧情文本` / `干员档案` / `泰拉大典` 发现。
- 解压位置：优先 `<skill>/corpora/`；skill 目录不可写时落到 `~/.cache/arknights-all-story/corpora/`。
- 想手动解压也可以：`unzip corpora.zip -d <skill目录>/`。

## 支持的两种语料格式

台词行两种都能解析（历史语料与新版语料格式略有差异）：

| 格式 | 示例 |
|---|---|
| 全角冒号（新版） | `阿米娅：博士，快走。` |
| 半角冒号+引号（旧版） | `"阿米娅"：博士，快走。` |

`【选项】`、`【分支】`、`【…】` 开头的行是玩家选项/程序标记，不会被当成台词或说话人；
`— 第N关（前）—` 是场景分隔。

关卡代号：新语料在文件名括号里（`003 0-1 坍塌 行动前(0-1_坍塌_BEG).txt`）；
旧语料文件名没有括号时，会从标题开头推断（`IS-1 雨落无声` → `IS-1`）。

## 升级语料

拿到新版本语料后（目录放在任意位置均可）：

```bash
cd <SKILL_DIR>
python scripts/build_index.py          --root "<新剧情目录>" --skill .
python scripts/build_operator_index.py --root "<新档案目录>" --skill .
python scripts/build_terra_index.py    --root "<新大典目录>" --skill .
python scripts/validate_skill.py
```

- 三个 build 脚本也会自动发现本机常见位置（`D:\xiaoshuo`、`C:\xiaoshuo`、`~`、`~/Documents`、`~/Downloads`）里以对应前缀开头的目录，挑修改时间最新的。
- 语料若放在 `<skill>/corpora/` 下，写进索引的是**相对路径**，整个 skill 目录可搬迁到别的机器。
- 升级后想把新语料也打进分发包：把更新后的三套目录放进 `corpora/`，重新 `zip -r corpora.zip corpora/` 即可。

## 查询时如何指定语料

优先级：`--root` 参数 > 环境变量 (`ARK_LORE_ROOT` / `ARK_OP_ROOT` / `ARK_TERRA_ROOT`) > 内置 `corpora/` > 索引里记录的路径 > 本机扫描。

## 验证

```bash
python scripts/validate_skill.py
```

依次检查：结构 → 三套语料文件数/条目数一致性 → 13 条命令冒烟 → 整词匹配回归（`timeline 多利` 不得误命中"维多利亚"）。

## 自建语料的目录约定

- 剧情：`<根>/主线/01 黑暗时代·上/*.txt` 与 `<根>/活动/05 支线/26 孤星/*.txt`，每个 `.txt` 一篇剧本，可选头部行 `# 来源 ...`、`# 抓取 ...`（会被跳过）。
- 干员档案：`<根>/<职业>/<N星>/<代号>.txt`，以 `## 基本信息` / `## 干员档案` 等 Markdown 小节组织。
- 泰拉大典：`<根>/<分类>/<条目>.txt`，另有 `泰拉年表.txt`（`## 纪元` / `#### 时期` / `- 事件` / `  出处：…`）。

## 版权

语料来自 PRTS wiki，内容版权归 © Hypergryph / 鹰角网络 所有；仅供个人学习与同人创作参考。
