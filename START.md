# 当前任务｜F002 既有轨迹的机理复核

**数据仍为 F002，上一轮提取为 F003，本轮交付编号为 F004。** 历史清理已经结束，不再删除、移动或压缩任何旧文件。只读本机现有记录，不启动 Fluent、不续算、不重新放粒、不占求解许可。

1. 先读 [协作约定](AGENTS.md)。在独立交接仓库核对 origin 和 main，保留本地改动，仅安全快进同步。核实 [CURRENT](CURRENT)、[F004 状态](status/F004.json) 与本机进度。只在 F004 是当前 pending 任务且没有重复作业或交付时接单。
2. 读 [F003 复核](reviews/F003.md)、[工作站快照](status/F003-workstation.json) 和 [本轮任务单](tasks/F004.md)。快照描述此前交接时刻。先查现有本机脚本和提取表，优先复用。不要重新执行历史清理或旧求解任务。
3. 在仓库根目录做下列检查。Windows 可用 `py -3` 替换 `python`。

```sh
python -B handoff.py status
python -B handoff.py verify F002
python -B handoff.py verify F003
python -B tools/recheck_f003.py
```

4. 工具仅复核归档表。按任务单完成逐包到端与首出分段、放粒与冲洗分窗、近壁定义敏感性，再按既有流程回传脱敏汇总。原始数据与清理记录留在本机。
