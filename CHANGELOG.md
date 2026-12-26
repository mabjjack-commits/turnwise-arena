# Changelog · 变更记录

## 0.2.0

### English

- `report` verifies a replay or built-in batch and exports a self-contained offline HTML file. Try the six rounds in [Split Vote](examples/split-vote.json) or compare six seat orders per seed with `--comparison`.
- `report --seat N` embeds only that seat’s observations and results, including public actions and outcomes for the whole match. Use it for post-match review. Only `--omniscient` embeds all three private views, the lineup and the seed.
- Repeating a subcommand option, even with the same value or a different alias, or mixing report scopes exits with status 2 before reading a log, printing results or creating files.
- `run relay --seat 2 --save referee.json` restricts terminal output to seat 2. **Keep the saved file private.** It still contains the complete referee log.
- Game rules, valid single-use commands and the `turnwise/v1` and `turnwise/batch-v1` JSON formats are unchanged. Existing logs need no migration.

The HTML work at `53c6c2a` and option checks at `9356c85` still used package version `0.1.0`. Identify older builds by commit. The source, installed command and zipapp now report `turnwise 0.2.0` with `--version`.

### 简体中文

- `report` 校验单局回放或内置策略批量结果后，生成可独立离线打开的 HTML 文件。可以试玩[六轮分歧投票样例](examples/split-vote.json)，也可以用 `--comparison` 对比每个种子下的六种座次。
- `report --seat N` 仅嵌入该席可见的观察和结果，包括全场已公开的动作和结局，适合赛后复盘。只有 `--omniscient` 会嵌入三席私有视角、策略阵容和种子。
- 子命令选项重复或报告视角冲突时，程序在读取记录、输出结果或创建文件前以状态码 2 退出。同一个值写两次、混用同一选项的不同别名也会被拒绝。
- `run relay --seat 2 --save referee.json` 只限制终端显示。**保存的文件仍是完整裁判记录，请勿分享给参与者。**
- 实验规则、选项只使用一次的合法命令，以及 `turnwise/v1` 和 `turnwise/batch-v1` 两种 JSON 格式保持不变，旧记录无需迁移。

加入 HTML 的 `53c6c2a` 和修复重复参数的 `9356c85` 均沿用 `0.1.0` 包版本，区分旧构建时请核对提交号。在本版中，通过源码、安装后的命令或单文件程序执行 `--version` 均显示 `turnwise 0.2.0`。

## 0.1.0

The original snapshot (`6620e70`) included Sluice, Relay and Lattice, deterministic replays, seat rotations and the adapter protocol.

初版（`6620e70`）包含 Sluice、Relay 和 Lattice 三个实验，可复验的回放、轮换座次对照及适配器协议。
