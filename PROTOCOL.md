# Controller and record format v1 / 接口与回放

[English rules](README.md) · [中文规则](README.zh-CN.md)

## One external seat / 单席输入

`play` replaces A by default. To control a different seat, name exactly one `input` and choose an order. All other seats use built-ins. With `--stdio`, stdout is exclusively newline-delimited JSON. The referee writes and flushes one observation, consumes one UTF-8 response line, then resolves the round. After the final response it emits one `end` object. Errors go to stderr.

`play` 默认替换 A。也可以在三个身份中指定一个 `input`，用 `--order` 调整座位。`--stdio` 每轮先输出一行观察，再从标准输入读取一行 UTF-8 动作。最后输出一行 `end`，错误写到标准错误流。

```sh
printf '%s\n' '{"action":"1"}' | python3 -m turnwise_arena play relay --stdio --seed 7 --rounds 1
```

```json
{"type":"observe","view":{"game":"relay","last":null,"legal":["0","1","2"],"private":{"signal":"2"},"public":{"accuracy_in_six":[5,4,3],"chair":0},"round":1,"score":0,"seat":0}}
{"result":{"actions":["1","0","0"],"error":null,"outcome":{"hit":false,"truth":"1","vote":"0"},"reward":1,"score":1},"type":"end"}
```

- `round` is one-based. `seat` is zero-based. `score` in an observation precedes this round. `last` is null initially and then has the same shape as the `result` shown above. It includes everyone's revealed actions in seat order, the public outcome, and only this player's reward, updated score and fallback reason.
- `public` has stock and priority for Sluice, reliability and chair for Relay, or charge, threshold and rotation for Lattice. `private` contains one of `value`, `signal` or `cost`. No observation includes the seed, unrevealed truth, other players' private draws, policies, current actions or scores.
- The reply must be exactly one JSON object with the single key `action` and a legal **string**. Plain `play` prompts for a digit instead. No subprocesses are launched by the CLI. It blocks waiting for input. A controller must impose deadlines externally and keep the seed, files and referee process separate from the participant.
- The default `abort` exits with status 2 on bad input. In `fallback` mode, `"0"` is applied with reason `invalid` (illegal value), `malformed` (encoding, JSON, schema or line size), `eof` (no more input), or `adapter` (callback exception). A line exceeding 1024 bytes including its newline permanently closes the reader for that match, so subsequent rounds receive `eof`. Record files reject duplicate keys, non-integer numbers and files over 1 MiB.

轮次从 1 开始，座位从 0 开始。`score` 是行动前的累计分。`last` 首轮为空，之后与 `result` 格式相同，包含上一轮公开动作和结果，以及自己的奖励、累计分和错误原因。当前轮其他人的动作、私有信息、种子和未公布真值均不发送。回复只能有 `action` 字段，值必须是合法字符串。超长行触发 `malformed`，之后该局按 `eof` 处理。交互读取会等待输入，超时与进程隔离由控制方负责。

## Trusted Python policy / 可信 Python 策略

Use the Python API to evaluate a local rule against fixed baselines. This one backs off after a shortage and otherwise asks for one unit when its value is high. A fresh callable is requested for each match in the batch. The factory receives no referee arguments.

下面的策略在前一轮储备不足时暂停申请，其他时候只在价值较高时申请一单位。批量调用时，每局开始均无参数调用一次工厂函数，建议把所有策略记忆保存在本局回调中。

```python
from turnwise_arena import Config, batch, project, run, verify

def make_policy():
    def decide(view):
        last = view["last"]
        if last and not last["outcome"]["safe"]:
            return "0"
        return "1" if view["private"]["value"] >= 2 else "0"
    return decide

config = Config("sluice", ("input", "reach", "select"), rounds=16, seed=10)
log = run(config, make_policy())
assert verify(log) == log
assert project(log, 0)[0]["view"]["last"] is None
report = batch(config, seeds=8, adapter_factory=make_policy)
assert len(report["matches"]) == 48
print(report["players"]["A"], report["failures"])
```

Use trusted callbacks only. The API passes a detached, allowlisted dictionary. This is an information boundary for cooperative implementations. Python callbacks can execute arbitrary code in the hosting process, so do not accept untrusted Python plugins. Factory initialization failures stop the batch. With `failure="fallback"`, individual decision failures are counted in each row and across the batch. Batch reports are summaries. To audit a specific row, run its seed and order again with the same deterministic callback and save the resulting log.

Python 回调只接收经过筛选、独立复制的观察字典，但仍然与引擎同进程运行。请勿加载不受信任的代码。初始化失败会中止批量实验。启用降级时，每次决策错误都会计入单局与汇总统计。若要审查某一局，使用相同的确定性回调、种子和座次重新运行并保存完整记录。

## Referee records / 裁判记录

`turnwise/v1` contains `config`, ordered `frames` and final `totals`. Each frame stores the pre-action `public`, all `private` draws and `hidden` state, resolved `actions`, per-seat `errors`, public `outcome`, `rewards` and cumulative `scores`. Arrays follow seats 0–2. Use `load(path)` to parse and verify or `verify(log)` for in-memory records. `project(verified, seat)` reconstructs exactly the observation followed by that seat's result. Passing an arbitrary dictionary directly to `project` skips verification.

Verification regenerates world draws and built-in choices, reuses the recorded input decisions or fallback reasons, then compares all fields and types. It checks internal consistency. It cannot authenticate who supplied an action or detect a fully recomputed replacement record. `turnwise/batch-v1` is a different, non-replayable summary format.

Named draws hash the ASCII text `turnwise/1/{seed}/{game}/{round}/{channel}/{counter}` with SHA-256. Read the first eight bytes as a big-endian unsigned integer. For a range of size *n*, accept values below *2⁶⁴ − (2⁶⁴ mod n)* and reduce modulo *n*. Start the counter at 0 and increment only on rejection. See [games.py](turnwise_arena/games.py) for channel names. There is no wall clock, ambient RNG or Python hash randomization in a run.

`turnwise/v1` 保存配置、逐轮裁判状态和最终分数。`load` 会先验证文件再返回记录，`project` 仅用于已生成或已验证的数据。复验会重算随机事件、内置策略和每轮结算，外部策略沿用已记录的动作或错误原因。它能检查一致性，无法认证动作来源，也无法识别完全重算后替换的记录。`turnwise/batch-v1` 仅为统计报告，不能直接回放。
