# F011｜七档细屑主方案

1. 按 [AGENTS](AGENTS.md) 核对独立交接克隆、远端和 main。仅在工作区干净时快进同步，核对 [CURRENT](CURRENT) 为 F011、[状态](status/F011.json) 为 pending，无同号交付或运行中的重复实例。阅读 [F010 复核](reviews/F010.md) 与 [任务单](tasks/F011.md)。
2. 在交接仓库根目录执行离线核验。Windows 可用 py -3 替代 python。下列命令不调用 Fluent。

```sh
python -B handoff.py status
python -B handoff.py verify F010
python -B tools/TC4_Li2017_weights.py --audit
python -B tools/f011.py plan
python -B tools/test_f010.py -v
python -B tools/test_f011.py -v
```

3. 先盘点记录程序、起场、现存作业及资源。F010 后期加载库曾遇到系统错误 4551。只用工作站允许的环境和接口。任务文件本身不授予许可。
4. 用户已明确授权本轮调用 Fluent、占用许可及新求解或续算时，先在仓库外独立副本进行立式和卧右短测，确认后直接推进 [七档主窗](tasks/F011.md#主窗与资源)。每侧连续产屑 240 ms，真停源冲洗 120 ms。资源不足时按单分组。不清盘、不覆盖旧工程、不影响其他会话。
5. 用 [核算工具](tools/f011.py) 先分档后合成。按[回传要求](tasks/F011.md#回传)检查、脱敏并一次回传。没有新增可复核配对量时保留 pending，说明具体障碍和恢复点。任务在 GitHub 上发布不会让本机自动开算。
