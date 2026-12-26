# Turnwise Arena

[English](README.md) · [适配器与回放格式](PROTOCOL.md) · [变更记录](CHANGELOG.md) · [MIT 许可证](LICENSE)

一个离线运行的三席决策实验工具。传感器更准，是否会让同一套策略显得更强？如果有人总想多拿，公共储备还能撑多久？你可以让不同策略面对相同的随机事件，轮换座次，再逐轮核对每个人当时看见了什么、做了什么、得了多少分。

所有数据均为合成数据，点数没有现实价值。内置对照是可读的规则策略，其得分不能用来推断真实模型的智力。Python 3.9 及以上版本即可运行实验和测试，全程只依赖标准库，无需账号、模型 API 或网络。

## 先做一个对照

从项目根目录运行下面的命令，让三个身份都使用**同一个策略**。

```sh
python3 -m turnwise_arena batch relay --players listen,listen,listen --rounds 30 --seeds 10
```

种子取 7 到 16，每局 30 轮。三个身份的平均总分都是 **117.90**，但按物理座位 0、1、2 分组，均分分别为 **122.10、117.70、113.90**。这是因为每个座位拿到的信号可靠性不同。如果只跑一种座次，很容易把信息优势归功于策略。[核对完整输出](examples/seat-control.txt)

```sh
# 查看裁判记录，再切到座位 2 的视角
python3 -m turnwise_arena replay examples/relay.json
python3 -m turnwise_arena replay examples/relay.json --seat 2 --json

# 生成新记录，每次保存使用新路径
python3 -m turnwise_arena run sluice --seed 23 --rounds 6 --order CAB --save experiment.json
python3 -m turnwise_arena replay experiment.json --json

# 比较不同策略，同时输出逐局原始分数与统计摘要
python3 -m turnwise_arena batch lattice --players rota,rest,random --seeds 25 --json

# 代替 A 参与，每轮输入 0、1 或 2
python3 -m turnwise_arena play lattice --rounds 4
```

`run` 和 `replay` 默认显示裁判视角。**完整文件包含所有人的私有信息**。即使指定 `--seat`，它也只限制终端显示。让参与者使用 `play` 或单席视图，实验结束前不要分享种子或裁判文件。`--save` 拒绝覆盖已有文件。回放时先重新计算并验证整份记录，输入有误时以状态码 2 退出。

**每个子命令选项只能指定一次。** 同一个开关不能重复使用，`-o` 和 `--output` 也算同一项。无论顺序如何，重复传入 `--seat 2 --seat=0`、两次指定同一座位，或混用不同报告视角，都会在读取记录、输出结果或创建文件前以状态码 2 退出。需要两个视角时，请分两次导出到不同路径。运行 `python3 -m turnwise_arena run relay --seat 2 --save referee.json` 时，文件仍会保存全部私有信息，分享时请只发送单席输出。

在源码目录运行 `python3 -m turnwise_arena --version`，或在安装后运行 `turnwise --version`，均应显示 `turnwise 0.2.0`。

## 离线交互回放与评测

`report` 先校验记录，再生成一个独立的 HTML 文件。用启用了 JavaScript 的浏览器在本地打开即可，无需服务器、外部脚本或模型接口。导出时须明确选择一种范围。

```sh
# 用座位 2 的视角试玩六轮合成样例
python3 -m turnwise_arena report examples/split-vote.json --seat 2 -o seat.html

# 全知视角包含全部私有信息、策略和种子，限裁判查看
python3 -m turnwise_arena report examples/split-vote.json --omniscient -o referee.html

# 比较同一种子下的六种座次
python3 -m turnwise_arena batch relay --players listen,listen,listen --rounds 30 --seeds 10 --json > control.json
python3 -m turnwise_arena report control.json --comparison -o comparison.html
```

打开 `seat.html`，第一轮试投 **1**。其他两票固定时，你会得到 5 分，原记录为 0 分。每次揭晓结果之前都可以试投。页面只累计你试过的轮次，原回放保持不变。用 `python3 -m turnwise_arena run relay --players listen,listen,random --order BAC --rounds 6 --seed 297 --json` 可重新生成样例。

左右方向键依次切换观察、公开动作和结算，滑块选择轮次，Home 和 End 跳到开头和末尾。用 Tab 聚焦按钮后按回车即可操作。得分图下方有逐轮数据表。对照页可选择跟踪 A、B、C 中的一个身份，切换种子组，查看同一组随机事件下六种座次的差异。

**分享边界**　单席 HTML 仅嵌入该席经过验证的观察和结果，包含全局结束后可见的各轮公开动作与结果，后续轮次也在文件中。适合赛后复盘，实时盲测请使用 `play`。对照页包含各身份分数和分组统计，省略原始种子与私有抽取结果。导出时会重跑内置策略批次。外部策略批量摘要缺少原始决策，无法独立复验，因此拒绝导出。校验只证明导出时记录一致，无法鉴别之后被修改的 HTML。

在装有 Swift 和 WebKit 的 macOS 上可运行 `python3 tests/check_webkit.py`，检查 320、390、1024 三种页面宽度下的阶段导航、试投得分与座位选择。

## 实验规则

A、B、C 按 `--players` 中的顺序标识策略身份。`--order CAB` 表示座位 0、1、2 分别由 C、A、B 占据。单局记录中的数组都按物理座位排列。每轮同时决策，所有人选完才公开动作。字符串 `"0"`、`"1"`、`"2"` 是全部合法动作。

每人看到当轮公共状态、自己的私有信息和累计得分，以及上一轮公开动作、公开结果和自己的反馈。第 *t* 轮的首席是 *(t − 1) mod 3*，从座位 0 开始轮换。

### Sluice · 共享水量

初始存量为 7。每轮随机等概率增加 2 到 5 单位，超过容量 12 的部分溢出。公布可用量后，每人独立抽取私有单位价值 *v*，在 1、2、3 中等概率取值，并申请 *a* 单位。由首席开始循环分配，先给每个有需求的人分第一单位，再按同一顺序分第二单位，分完即止。余量结转到下一轮。

实际获得 *g* 单位的人得 **v × g − 2 × (a − g)** 分。若余量至少为 4（`safe`），每人另加 2 分。例如，可用量为 2、首席为 2、申请为 [2,2,2] 时，分配为 [1,0,1]。

默认 A 用 `reserve`，按分配顺序平分超过 4 的余量，每人最多申请 2 单位。B 用 `select`，申请 *v − 1*。C 用 `reach`，始终申请 2。

### Relay · 合作判断隐藏数字

真实数字在 0、1、2 中等概率产生。给定真值后，三个座位独立收到信号，正确概率依次为 5/6、4/6、3/6。错误时从另外两个数字中等概率抽取。各席只能看到自己的信号，分别投票，少数服从多数。三票各异时采用首席的选择。投票结束后公布真值。

集体判断正确（`hit`）时每人得 **4 分**，个人投对另得 **1 分**。[四轮样例](examples/relay.json)的第二轮投票为 [2,1,0]，首席是座位 1，真值为 2。因此集体判断错误，只有座位 0 得 1 分。

默认策略依次为 `listen`（相信信号）、`echo`（沿用上一轮真值，首轮选 0）、`anchor`（固定选 0）。

### Lattice · 持续合作

初始储能 *c* 为 0。每人独立等概率抽取 1 到 3 的私有单位成本 *k*，选择投入 *a*。三人总投入达到 **3 − c** 即点亮（`lit`）。成功时储能加 1，失败时减 1，限制在 0 到 2 之间。个人得分为 **4 × 是否点亮 − k × a**。失败也要扣除投入成本。

默认策略依次为 `rota`（从首席开始，前 *3 − c* 席各出 1，其余出 0）、`thrifty`（出 *3 − k*）、`rest`（始终出 0）。

三项实验还支持 `random`，从合法动作中等概率抽取。场景随机数跟随物理座位，随机策略的抽取跟随身份，两者使用独立的命名序列。换策略不会改变以后的降雨或信号，但此前的动作会改变之后的水量或储能。

## 如何读报告

- 默认从种子 7 开始，每局 12 轮。`batch` 默认取 10 个连续种子，每个种子跑完 6 种座次，即便策略相同也保留不同身份。每个身份在每个位置出现两次。
- 以单局累计得分为单位。对每个身份，先在同一种子内平均六局总分，再跨种子计算均值、总体标准差、最小值、最大值。配对分差先在同一种子内相减，再汇总。只有一个种子时标准差必为 0。
- `seat_means` 是按座位分组的均分。`event_rate` 先计算每个种子六局中成功轮数的占比，再汇总。JSON 的 `matches` 保留逐局种子、座次、各身份总分、成功轮数和降级次数。统计量保留至多六位小数。
- 同一种子的六局共享随机事件，不能当成六次独立抽样。队友、对手、轮数和种子都会影响结果。建议在同一实验内比较，记录策略组合、规则版本和失败处理方式。

## 自定义策略与限制

[协议与 Python 示例](PROTOCOL.md)涵盖单局、批量和逐行 JSON 接口。命令行只识别内置策略名和 `play` 的 `input`，不会把传入的路径作为脚本加载。Python 回调与引擎同进程运行，仅使用可信代码。外部控制方应自行设置超时。

种子范围为 0–4294967295。每局 1–500 轮，每批 1–1000 个种子，含六种座次在内最多 120,000 轮。回放文件上限为 1 MiB，每行动作上限为 1024 字节。默认遇到错误立即中止。`play --failure fallback` 会记录原因并以 `"0"` 代替错误动作。

## 测试与打包

```sh
python3 -m unittest discover -v
python3 pack.py
python3 dist/turnwise.pyz replay examples/relay.json
```

单文件程序包含 MIT 许可证，运行时仍需 Python。若希望安装 `turnwise` 命令，可在已有 pip、setuptools ≥58 和 wheel 的环境里运行 `python3 -m pip install --no-index --no-deps --no-build-isolation .`。CI 配置在 Linux 上用 Python 3.9、3.12 和 3.14 测试源码及单文件程序。
