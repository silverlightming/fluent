# F010｜连续产屑与停屑清腔

1. 按 [AGENTS](AGENTS.md) 检查独立交接仓库、远端和工作区，干净时快进同步。确认 [CURRENT](CURRENT) 为 F010、[状态](status/F010.json) 为 pending，且没有同号交付或运行中实例。读 [F009 复核](reviews/F009.md) 和 [F010 任务单](tasks/F010.md)。
2. 在仓库根目录核验旧表，Windows 可用 py -3 替换 python。下列命令不启动 Fluent。

```sh
python -B handoff.py status
python -B handoff.py verify F001
python -B handoff.py verify F002
python -B handoff.py verify F003
python -B handoff.py verify F005
python -B handoff.py verify F009
python -B tools/f010_archive.py
python -B tools/test_f010_archive.py -v
python -B tools/test_f010.py -v
```

3. 先用本机旧轨迹按实际时钟重建库存，检查分方位资料和资源。复核端的旧表计算及合成测试不算本轮新结果。
4. 有用户本轮明确求解与许可授权、满足任务单的可比性和资源条件后，直接在独立副本执行长算。主对照为立式与卧右 50 µm，连续放粒 240 ms，真正停屑，保持转速和冲液 120 ms。按单内顺序扩展方位与敏感性，保留不支持假设的结果。禁止清盘、覆盖旧档或影响其他作业。
5. 用 [逐步核算工具](tools/f010.py) 对照本机统计，按[回传要求](tasks/F010.md#回传)一次回传脱敏汇总。无法长算也要交接可复核的新离线结果。没有新增配对数据则保留 pending 并说明具体障碍。
