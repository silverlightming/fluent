# F012｜先补 20 和 100 μm，复用 F010 的 50 和 75 μm

## 先核对本机作业

1. 按 [AGENTS](AGENTS.md) 检查工作站现存会话、独立交接克隆和 main。保留未提交变更，仅在干净克隆快进同步。核对 [CURRENT](CURRENT) 为 F012 和 [F012 状态](status/F012.json) 为 pending，确认无同号交付或重复实例。只在用户本轮明确授权范围内执行。
2. 若 [F011](tasks/F011.md) 尚未启动，暂缓七档。若已经启动，不打断，按原授权收尾，两个任务不争用许可。已有 F011 导出时，先同步最新交接工具，再按原单单独 check、publish 和 verify F011。原任务发布于 275ccd1119db7c1d3cd840e4236bf7056cbd6282，摘要记清起始版本，清单记录实际回传基线。仅在 CURRENT 为 F012 且原单未变、[F011 状态](status/F011.json) 为 pending 时适用。不要改 CURRENT。
3. F011 交回后重新快进同步、确认 F012 仍待办。F011 的缺项与 F012 分开记录。若有其他会话在用资源，先完成可独立进行的离线核算，不停止他人作业。

## 执行 F012

先读 [F010 复核](reviews/F010.md) 和 [F012 任务单](tasks/F012.md)。在交接仓库根目录执行以下离线检查，Windows 可用 py -3 替代 python。

```sh
git pull --ff-only
python -B handoff.py status
python -B handoff.py verify F010
python -B tools/f012.py
python -B tools/test_f010.py -q
python -B tools/test_f011.py -q
python -B tools/test_f012.py -q
```

核实起场、系统允许的记录方式、许可与资源。仅在用户明确授权使用 Fluent、占用许可及新求解或续算后做短测，核对后按任务单推进两端点。每侧连续产屑 240 ms，停源冲洗 120 ms。保留历史工程，在仓库外单会话串行运行。仅按授权回传脱敏的 F012 汇总。

GitHub 发布不触发本机求解。没有新增可核验配对量就保留 pending，说明实际进度、障碍与恢复点。遇到远端更新先同步重查，不强推、不重跑。
