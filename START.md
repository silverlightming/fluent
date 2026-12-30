# F009｜先查壁面，再做 50 与 75 µm 配对

1. 按 [协作约定](AGENTS.md) 使用独立交接仓库。核实远端、分支和工作区，干净时快进同步。确认 [CURRENT](CURRENT) 为 F009、[状态](status/F009.json) 为 pending，无同号交付或在运行的实例。阅读 [任务单](tasks/F009.md) 和 [F008 复核](reviews/F008.md)。
2. 在仓库根目录执行下列离线检查。Windows 可用 py -3 替换 python。自测只检查归档和算法，不能代替壁面核查。

```sh
python -B handoff.py status
python -B handoff.py verify F001
python -B handoff.py verify F002
python -B handoff.py verify F006
python -B handoff.py verify F008
python -B tools/f009.py
python -B tools/test_f009.py -v
```

3. 先做任务单第一阶段。核查旧档时不打开 Fluent、不占许可。明确区分 F002 的几何疑点和 F001 的换向对照。保留原始工程，只向独立新目录写入。
4. 依用户本次实际指令执行。仅在用户明确授权本轮条件式新求解、且第一阶段通过后，才允许在副本上使用 Fluent 和许可做第二阶段。两水场串行，各自同场比较 50、75 µm。不得新增其他工况、删除存档或干预其他作业。未通过时按实交回离线结果，不为了凑齐八格绕过检查。
5. 按[回传要求](tasks/F009.md#回传)一次交回。报告实际进度、提交号及缺项。仓库任务单只传递方案，不能自行启动工作站或扩大用户授权。
