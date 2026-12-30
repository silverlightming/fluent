# F008｜粒径、重力方向与颗粒到达铜套端的过程

1. 依 [AGENTS](AGENTS.md) 核对独立交接仓库与远端 main，保留未提交改动，干净时快进同步。确认 [CURRENT](CURRENT)、[F008 状态](status/F008.json)、[任务单](tasks/F008.md) 一致，当前 pending 且没有交付冲突或同号在运行才接单。
2. 本轮只读已有存档，做离线后处理。禁止启动、续算或控制 Fluent，禁止调用许可、重放 DPM、改工况或清理磁盘。工作文件写到仓库外和原工程外的新目录。
3. 读 [F007 复核](reviews/F007.md) 和 [独立粒径试算](reviews/F007-size.md)。在仓库根目录检查，Windows 可用 py -3 替换 python。

```sh
python -B handoff.py status
python -B handoff.py verify F001
python -B handoff.py verify F004
python -B handoff.py verify F006
python -B handoff.py verify F007
python -B tools/f008.py --sensitivity
python -B tools/test_f008.py -v
```

4. 这些命令只复核旧表与独立算例。继续查本机 P48/F001 反弹及交换方向记录，拆解同水场换向效果，再按 F002/F006 存档筛查新粒径的几何可行性。能做的部分分别完成，不以旧表或自测冒充新结果。
5. 按[回传要求](tasks/F008.md#回传)提交脱敏汇总，报告提交号与缺项。无新增可核验配对数值则保留 pending。
