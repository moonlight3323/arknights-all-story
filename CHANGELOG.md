# 更新日志

## v1.2.0 (2026-12-10)

- 新增泰拉大典语料：`wiki / wikis / wikisearch / timeline` 四条命令，覆盖地理/组织/角色/百科与 900+ 事件的官方年表
- 新增干员档案语料：`op / ops / opsearch` 三条命令，覆盖 470+ 名干员档案、六维、语音
- 整词匹配：`timeline` 默认整词（`--substring` 退出），`search/opsearch/wikisearch` 支持 `--exact`；用实体名词典解决「多利」误命中「维多利亚」问题
- 干员语音解析修复（443 名干员的语音可检索）
- 档案 `【】` 字段解析修复（出身地/种族/生日不再丢失）
- 新增安装器 `install.py`（dsh/claude/codex/project/自定义目标 + `--auto-build` 自动探测语料构建）
- 面向 GitHub 发布：README / LICENSE（MIT + 游戏内容免责）/ .gitignore / docs/DATA.md；构建产物不再入库
- `validate_skill.py` 区分「未构建」与「索引腐坏」：全新 clone 直接运行给出构建指引并返回 2，不再刷出 10 项 FAIL；生成类 references（含 07）只在已构建时才要求存在

## v1.1.0 (2026-12-10)

- 剧情语料升级至「星星不愿入睡」（1767 篇 / 783 万字，+2 支线）
- 语料目录自动发现（版本目录改名无需改代码）
- `show` 跨篇章歧义保护；`--range/--grep/--max-lines` 有界输出
- 硬规则新增：闪回陷阱（`who` 首末登场 ≠ 剧情时间）、档案 ≠ 剧情当前状态

## v1.0.0 (2026-12-10)

- 首个版本：剧情文本检索（`arcs/toc/show/search/who/grep/head`），主线 18 章 + 活动支线索引，剧情脉络速览
