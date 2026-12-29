# F005｜电极工作端颗粒停留和局部电场

本轮沿用 F002 的 AV、AH、BV、BH 四组存档。只做离线仿真后处理。保留原始文件、旧结果和检查点。不启动或续算 Fluent，不改工况，不重新放粒，不清理磁盘。

1. 按 [协作约定](AGENTS.md) 核对独立克隆、远端 main 与工作区。快进同步后核对 [CURRENT](CURRENT) 和 [F005 状态](status/F005.json)。只有当前 F005 待办且无重复交付或运行中任务才接单。
2. 读 [F004 复核](reviews/F004.md) 与 [F005 任务单](tasks/F005.md)。本轮以仓库任务单为准，计算工具已随仓库提供，无需另取附件。
3. 在仓库根目录核实归档并自测，Windows 可用 py -3 替换 python。

```sh
python -B handoff.py status
python -B handoff.py verify F002
python -B handoff.py verify F004
python -B tools/recheck_f004.py
python -B tools/f005.py
```

4. 自测只查工具与旧表。继续读取本机真实轨迹和旋转电极几何，执行任务单的分窗配对、距离复核和场强分析。数据缺失时保留可算项，列明未覆盖部分。在本机保存图和脚本，按任务单回传脱敏汇总。
