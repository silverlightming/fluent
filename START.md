# F007｜加工带换液、局部积气和低速区

1. 依照 [AGENTS.md](AGENTS.md) 核实交接仓库、远端及 main。保留未提交改动，工作区干净时快进同步。核对 [CURRENT](CURRENT)、[F007 状态](status/F007.json) 和 [任务单](tasks/F007.md)。仅接当前 pending、未重复交付且无运行中同号任务的 F007。
2. 本轮只读使用 F002 已存四组数据、示踪记录和 F003–F006 分区脚本。只做离线后处理。禁止启动、控制或续算 Fluent、占用求解许可、重放 DPM、改工况及清理磁盘。脚本、临时文件和图置于仓库与原工程以外的新目录。
3. 阅读 [F006 复核与独立试算](reviews/F006.md)，在仓库根目录运行下列检查。Windows 可用 py -3 替代 python。

```sh
python -B handoff.py status
python -B handoff.py verify F002
python -B handoff.py verify F004
python -B handoff.py verify F006
python -B tools/f007.py
python -B tools/test_f007.py -v
```

4. 以上只复算公开汇总和测试辅助函数。继续读取本机原存档，先核实各变量的时间分辨率，按[任务单](tasks/F007.md)完成局部换液、气体收支和低速区分析。若字段不全，继续独立可算项。
5. 按[回传要求](tasks/F007.md#回传)检查并交接脱敏结果，报告远端提交号、实际覆盖和缺项。没有新增配对数据时保持 pending，不能提交自测结果充数。
