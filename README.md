# agy-writer

让 Claude Code 把一个边界清楚的**写作任务**（起草、改写、润色、压缩、翻译）交给本机的 Antigravity CLI（`agy`）去做，并为每次运行留下完整记录。做法照搬 `codex-worker`：wrapper + 固定前言 + Claude Code 子代理。Python 3.9+，只用标准库。

默认模型 `gemini-4-neon`（也可用 `gemini-4-hydrogen`）。推理强度没有默认值，每个任务按需在 low / medium / high / xhigh 中选择。

## 组成

| 文件 | 作用 |
|---|---|
| `agy_write.py` | wrapper：限制模型和推理强度，控制并发，组装 `agy` 命令，记录每次运行 |
| `preamble.md` | 每个任务前自动加上的写作规则（可在配置里换成自己的） |
| `report_contract.md` | 每个任务末尾固定附加的结束回执格式 |
| `agent/agy-writer.md` | Claude Code 子代理模板，由 `install.py` 填入本机路径 |
| `install.py` | 把子代理装到 `~/.claude/agents/`（所有项目可用）或某个项目的 `.claude/agents/` |
| `tests/` | 用假的 agy 测试 wrapper，不联网、不耗额度 |

## 安装

```
python3 install.py --check
python3 install.py                  # 或 python3 install.py --project <项目路径>
```

然后重启 Claude Code 或新开会话。之后可以让 Claude 用 `agy-writer` 子代理派写作任务，或直接运行：

```
python3 agy_write.py --name essay-intro --effort medium --prompt-file brief.md
```

## 用法

```
python3 agy_write.py --name <slug> --effort <low|medium|high|xhigh> [--model <id>]
                     [--continue | --resume <conversation_id>] [--add-dir <目录>]...
                     [--with <额外前言名>]... [--timeout <秒>] [--wait <秒>]
                     [--root <目录>] [--prompt-file <文件>]      # 也可以从标准输入传入任务
```

- **模型**：只接受 `allowed_models` 里的模型，第一个是默认值。
- **推理强度**：`--effort` 必须给，没有默认值。参考：`low` 用于校对、改格式、小修小补；`medium` 用于常规起草、改写、翻译、压缩短文；`high` 用于长文、搭论证和结构、风格要求严格的稿子；`xhigh` 用于最难的稿子，比如要综合大量材料的长章节、微妙的论证、最看重质量的终稿润色。总调度没指定时，子代理按简报自己选，并在汇报里说明。
- **模型与强度的对应**：agy 的模型名带强度后缀，wrapper 会传如 `--model gemini-4-hydrogen-xhigh --effort xhigh`。每个模型能用哪几档写在 `model_efforts` 里：neon 和 hydrogen 都有 low 到 xhigh 四档，选了模型没有的档会报错（退出码 2）。
- **权限**：`--mode accept-edits` 加 `--sandbox`。agy 可以读写文件、可以联网搜索（`search_web`），但无头模式下**shell 命令一律被拒**，除非你在 agy 自己的 `~/.gemini/antigravity-cli/settings.json` 的 `permissions.allow` 里放行。被拒的操作记在 `meta.json` 的 `denied_actions`。
- **任务怎么传**：任务通过标准输入以一条 stream-json 消息交给 agy（`{"event":"user","message":{"content":...}}`），没有命令行长度限制。
- **继续写**：`--continue` 接着同一个 `--name` 最近一次的对话（记在 `<runs_dir>/sessions.json`），适合“按意见改第二稿”；`--resume <id>` 接指定对话。
- **工作目录外的文件**：用 `--add-dir` 加进来。
- **退出码**：一般与 agy 相同；agy 退出码为 0 但结果不是 `SUCCESS` 时返回 1；`2` 是参数或规则错误；`75` 是并发名额已满，可加 `--wait 600`。

## 结束回执

wrapper 每次都在任务正文后空一行，附上 [report_contract.md](report_contract.md)。自定义 `preamble`、`--continue` 和 `--resume` 都保留这段要求。文件缺失时 wrapper 以退出码 2 退出。

agy 的最后一条消息以回执开头，随后写报告及任务要求直接返回的正文。例如，已写完引言、需要总控选定后续依据时：

```text
OUTCOME: blocked
FILES: drafts/intro.md; notes.md
QUESTION: 后续章节应以哪一版为准？
OPTIONS: 初稿 | 修订稿
```

- `done` 表示任务完成。材料中的问题写进报告。单条论断缺少来源时按前言插入占位符。
- `blocked` 表示需要总控回答才能继续。只有此时填写 `QUESTION` 和 `OPTIONS`。子代理原样转交问题和选项，等待总控决定，不能代答或自行续跑。
- `failed` 表示无法完成且总控回答也无济于事。报告中说明原因。

`FILES` 列出写过或修改过的文件，路径间用 `;` 加空格分隔。根目录内用相对路径，外部用绝对路径，未写文件填 `none`。

wrapper 从 `last_message.md` 提取每个键首次出现在行首的值，容忍大小写差异、列表符号、粗体和反引号。消息缺失或为空时，下列 `meta.json` 字段均为 `null`。

| 字段 | 含义 |
|---|---|
| `outcome` | 小写的 `done`、`blocked` 或 `failed`，缺失或非法时为 `null` |
| `outcome_raw` | `OUTCOME` 的原始值，保留大小写，缺失时为 `null` |
| `question`、`options` | 仅在 `blocked` 时记录问题和按竖线拆分、去掉首尾空白的选项列表，否则为 `null` |
| `reported_files` | 回执中的文件列表，`none` 或 `-` 记为 `[]`，缺少 `FILES` 行记为 `null` |
| `unreported_changes` | 检测到但回执没列出的路径，按字典序排列 |
| `reported_not_detected` | 回执列出但未检测到的路径，按字典序排列，跳过 `exclude_from_changes` 和 `runs_dir` 下的路径。根目录外的路径只核对 `files_written_by_agy` |

检测结果取 `files_written_by_agy` 和 `changed_files` 的并集。核对时三份路径统一用 `/`，去掉开头的 `./`，根目录内的绝对路径转成相对路径。若两种检测结果都为 `null`，或 `reported_files` 为 `null`，两个差异列表均为 `null`。已核对且没有差异时为 `[]`。

标准输出紧跟 `STATUS` 打印 `OUTCOME: <值>`，缺失时打印 `OUTCOME: MISSING`，非法时打印 `OUTCOME: INVALID (<原值>)`。`blocked` 时另打印 `QUESTION` 和 JSON 格式的 `OPTIONS`。只有非空的差异列表才会以 `UNREPORTED_CHANGES` 或 `REPORTED_NOT_DETECTED` 打印为 JSON。回执和文件差异都不改变退出码。

## 配置

三层，后者覆盖前者：内置默认值 → `~/.agy-writer/config.json` → `<根目录>/.agy-writer.json`。

```json
{
  "allowed_models": ["gemini-4-neon", "gemini-4-hydrogen"],
  "model_efforts": {
    "gemini-4-neon": ["low", "medium", "high", "xhigh"],
    "gemini-4-hydrogen": ["low", "medium", "high", "xhigh"]
  },
  "max_concurrent": 4,
  "mode": "accept-edits",
  "sandbox": true,
  "timeout": 1800,
  "agy_bin": "",
  "runs_dir": ".agy_runs",
  "preamble": "",
  "extra_preambles": {"style": "STYLE.md"},
  "lock_dir": "",
  "track_changes": true,
  "max_scan_files": 20000,
  "exclude_from_changes": [".git/", "node_modules/", ".venv/", "__pycache__/"]
}
```

每次运行的记录在 `<runs_dir>/<UTC时间>_<name>/`：`prompt.md`、`stdin.jsonl`、`command.txt`、`events.jsonl`、`last_message.md`、`stderr.log`、`meta.json`。`meta.json` 记录模型、强度、状态、token 用量、对话 id、agy 写过的文件（`files_written_by_agy`，来自事件流）、运行前后有变化的文件（`changed_files`，只比较大小和修改时间；文件数超过 `max_scan_files` 时为 `null`）、被拒的操作和工具错误。

## 风格

agy 每次运行从零开始。把固定的风格要求写进根目录的 `AGENTS.md`（前言要求它遵守），或写成 `STYLE.md` 再在配置里登记为 `extra_preambles`，用 `--with style` 加进任务。

## 测试

```
python3 -m unittest discover -s tests -v
```

测试使用假 agy，可用 `FAKE_AGY_RESPONSE` 指定最后一条消息。此前用真实的 agy 1.5.9 跑通过冒烟测试：gemini-4-hydrogen-xhigh 精简一句话（约 16 秒）。Windows 未验证。
