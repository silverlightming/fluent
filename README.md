# Fluent 电铣削协作

[工作站入口](START.md) · [当前任务号](CURRENT) · [首轮任务 F001](tasks/F001.md) · [首次交接状态](status/F001.json) · [80 ms 图表摘录](reviews/F000.md)

这座仓库用于下发任务和回传小型复核结果。Fluent 工程与原始求解文件保留在工作站。仓库公开，推送前检查所有拟上传内容。

[当前任务 F012 · 20、50、75、100 μm 立卧对照](tasks/F012.md) · [F011 · 七档细屑的连续积屑与停源冲洗](tasks/F011.md) · [F010 复核](reviews/F010.md) · [F010 原始汇总](results/F010/summary.md) · [F010 任务](tasks/F010.md) · [F009 复核](reviews/F009.md) · [F009 原始汇总](results/F009/summary.md) · [F008 复核](reviews/F008.md) · [F008 原始汇总](results/F008/summary.md) · [独立粒径试算](reviews/F007-size.md) · [F007 复核](reviews/F007.md) · [F007 原始汇总](results/F007/summary.md) · [F006 复核](reviews/F006.md) · [F001 重浮力换向](reviews/F001.md)

[F003 交接快照（2026-12-29）](status/F003-workstation.json) · [复核摘要](results/F003/summary.md) · [配对数据](results/F003/metrics.csv) · 任务状态以 [CURRENT](CURRENT) 和对应编号的状态文件为准。

## 两句话完成日常交接

1. 对工作站上的 Codex 说 **同步并执行当前任务**。它在独立的交接仓库里执行 `git pull --ff-only`，读取 `CURRENT`、对应的任务单和状态。按 [AGENTS.md](AGENTS.md) 办理。仓库本身不会启动工作站。新求解的范围与许可须在用户指令中明确。
2. 工作站报告已推送后，对负责复核的会话说 **Codex 跑完了**。该会话读取 GitHub 上 `main` 的最新提交，从同一提交读取 `CURRENT` 和 `status/<编号>.json`。只有状态为 `submitted` 且文件清单完整时才开始分析。未提交时说明缺项，避免把上轮结果当成本轮结果。

F012 优先。F011 若已在运行，按[工作站入口](START.md)单独收尾回传。复核时同步看 [F011 状态](status/F011.json) 与 [F012 状态](status/F012.json)，结果互不替代。

## 首次接入

在求解工程以外的独立目录使用 Git 和 Python 3.9 以上版本。已克隆时复用现有专用副本。Windows 可用 `py -3` 替换 `python`。

```sh
git clone https://github.com/silverlightming/fluent.git fluent-handoff
cd fluent-handoff
python handoff.py status
```

Git 沿用工作站现有登录和提交身份。请勿把凭证发到聊天或写入仓库。接入后核对当前任务与本次授权。若已提交，先检查提交号，不重复运行。

## 一轮任务的文件

| 文件 | 负责人 | 用途 |
|---|---|---|
| `CURRENT` | 复核端 | 当前编号，例如 F001 |
| `tasks/<编号>.md` | 复核端 | 输入、范围、指标及停止条件 |
| `status/<编号>.json` | 双方 | 复核端创建 pending，工作站回传时变为 submitted，复核结束改为 reviewed |
| `results/<编号>/summary.md` | 工作站 | 可核验结论、方法、缺失项及局限 |
| `results/<编号>/metrics.csv` | 工作站 | 带单位、模型和观察窗口的成对数值 |
| `results/<编号>/manifest.json` | 自动生成 | 任务所在提交、交付时间与两个文件的字节数和 SHA-256 |
| `reviews/<编号>.md` | 复核端 | 复算、疑点和下一步建议。F000 为首次图表摘录 |

新任务由复核端一次提交任务单、pending 状态和 CURRENT。对下一轮采用新编号，已交付目录保留历史。更正结果也另用编号，并写明替代关系。单独的 GitHub 提交只表示文件交接成功，不代表科学结论得到确认。

## 准备和回传

在仓库之外创建一个只含下列两个 UTF-8 文件的文件夹。先检查内容，随后用实际目录替换示例路径。校验命令不联网。发布命令只提交这两个文件、生成的清单及该任务状态。脚本从指定仓库创建临时副本并核对提交，使用普通快进推送，不处理工作站暂存区。完成后同步专用副本。

```sh
python handoff.py check F001 ../export-F001
python handoff.py publish F001 ../export-F001 --reviewed
git pull --ff-only
python handoff.py verify F001
```

- `summary.md` 包含任务编号、数据来源简称、实际终点、两组覆盖范围、检查结果、局限和下一步。仅保留允许公开的内容。
- `metrics.csv` 首行必须为下述字段，英文逗号分隔。用不带百分号的数值写百分数，正常姿态差按任务单指定的卧式刀位减立式计算，刀位写入 model 并在摘要中定义。换向等特殊对照按对应任务单定义两列，均取 horizontal 减 vertical。差值用同列的数值尺度，百分数的差值单位为百分点。

```csv
metric,model,weight_pct,cohort,age_ms,unit,vertical,horizontal,delta_h_minus_v,quality
```

`model` 标记物理模型，`weight_pct` 为上部产屑权重。用 `cohort` 标明出生窗或累计时钟，`age_ms` 只填随访粒龄，累计指标留空。`unit` 支持 pct、ms、count、ratio。`quality` 填 observed、estimated 或 unavailable。不可计算的行将三个数值全部留空，并在摘要中解释。不能以零代替缺失。差值按两列输出值直接相减，绝对舍入容差为 0.000001。

若看到超时或推送冲突，先同步并核对同一编号的状态、清单和提交记录，保留本地导出。禁止强推、重置、合并不明内容或自动重跑求解。离线自检用 `python -m unittest -v`。
