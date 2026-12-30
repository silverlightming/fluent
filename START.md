# F006｜球头对置区颗粒迁移与局部场强

只读使用 F002 四组 80 ms 存档及 F005 本机脚本。只做离线后处理，不启动或续算 Fluent，不调用求解许可，不改工况，不删除或覆盖工程文件。

1. 按 [AGENTS.md](AGENTS.md) 核实独立克隆和远端 main。保留未提交改动，干净时快进同步。核对 [CURRENT](CURRENT)、[状态](status/F006.json) 和 [任务单](tasks/F006.md)。仅在 F006 为当前 pending 且无冲突、重复交付或同任务正在执行时接单。
2. 读 [F005 复核](reviews/F005.md) 和 [F005 汇总](results/F005/summary.md)。在仓库根目录检查存档并自测。Windows 可把 python 换成 py -3。

```sh
python -B handoff.py status
python -B handoff.py verify F002
python -B handoff.py verify F005
python -B tools/f005.py
python -B tools/f006.py
```

3. 以上命令只查历史表和合成样本。继续用本机存档依次复现旧口径、冻结几何分区、重算球头暴露与局部场强，按任务单判断结论。优先用具备 NumPy 的已有 Python 环境。缺精确曲面或图片仍完成可核实的部分。
4. 在仓库和求解工程之外保留脚本与图。仅按[任务单末节](tasks/F006.md#回传)交接脱敏汇总，回报远端提交号、核验与缺项。不得把自测或 F005 旧结论当作 F006 的新结果。
