# TobiiVideoLab 验收记录

本机 Windows x64，独立 uv CPython 3.11.18，Qt 6.12.1，PyInstaller 6.22.3。测试数据不纳入版本控制。

## 结果

| 阶段 | 实际执行结果 |
|---|---|
| M0 | 读取系统 Stream Engine 4.25.0.3，查询 13 个公开流。驱动提供 33 Hz，3 秒实采注视点 101 行，其中 99 行有效。gaze_data 订阅返回权限错误 2，未启用瞳孔。 |
| M1 | 首轮指定 8 项测试通过。Mock 10 秒录制 900 行，90.00 Hz，97% 有效。读回校验、空值和重复编号保护通过。 |
| M2 | Mock 与实机均使用 QMediaPlayer、QAudioOutput、QVideoSink 播放、暂停、继续、跳转、时段标记、停止和回读。实机播放时报告 user_away。逐行核对无效注视值均为 n/a。 |
| M3 | 640×360、30 fps 的整段和选区视频均通过时长误差小于 0.2 秒、H.264、yuv420p 与音轨校验。另以非静音噪声测试 AAC 解码信号及长度。密度矩阵和概率矩阵尺寸、范围与归一化检查通过。 |
| M4 | 已知轨迹的三段注视和 120 ms 缺失间隙正确识别。两名 Mock 被试、两种条件生成四套派生物和一份比较报告，检查了嵌入式 HTML、PNG、SVG、PDF、差异矩阵与 Pro Lab 风格 TSV。 |
| M5 | 26 项自动化测试通过。异常退出子进程的三张临时表恢复成功，冲突保护通过。中文目录和断连异常注入测试通过。 |

### 5 分钟实机稳定性

- 采集时长 300.005 秒，8991 个 Qt 视频帧，9937 行注视记录，中位采样率 33.10 Hz。偏移变化中位数 0.001 ms，最大 0.098 ms。头姿、事件、标记和注视表通过读回校验。
- 此次设备持续报告离开，眼动有效率 0%。该回归验证持续回调、时间戳、缺失值与写盘。它不能验证参与者实际注视落点或校准精度。首次 M0 探测收到有效眼动，两次结果均保留在本地独立目录中。
- 310 秒、640×360 的测试片合成后存在音轨且通过编码与时长检查。预热后主进程工作集采样极差 0.66 MiB，不包括 ffmpeg 子进程。
- 模拟 USB 断连通过向设备处理函数注入错误验证异常上报、线程退出与退订释放。未实际拔插 USB。二维校准仅做能力查询，未写入设备。没有进行真人 5 点或 9 点精度评估。

### 最终成品

- onedir 包含 QtMultimedia 插件、configs、Matplotlib 数据和 imageio-ffmpeg 自带的 ffmpeg。未捆绑系统 Tobii DLL。已核对便携包内 1243 个文件的 ZIP 校验。
- 在同一台 Windows 机器以独立工作目录和白名单环境变量启动，PATH 仅包含系统目录，不依赖 Python、Conda、uv、Git 或外部 ffmpeg。无命令行参数启动的窗口响应正常，关闭后退出码为 0。未在其他实体机器或全新 Windows 虚拟机测试。
- 打包版在缩放因子 1、1.25、1.5 下分别完成 Mock 采集、标记、暂停、继续、跳转、热图、带音轨 MP4、AOI 与独立报告。以 Qt 缩放因子模拟 DPI，不更改系统显示设置。对 640×360、1440×1080、720×1280 白色画面实际像素边界逐一核对，三种缩放下最大矩形误差分别为 0.25、0.75、1.375 px。结果反映画布映射，不代表眼动仪的测量精度。
- 打包版在 100% 缩放下还完成了实机采集测试，收到 105 个注视点回调，33.10 Hz，有效率 0%。未使用模拟值替换。Pro Lab 风格导出按参考数据集列名验证，未在商业软件内导入测试。

## 复测命令

在仓库根目录使用 PowerShell。各命令生成新目录，保留旧结果。硬件命令需要连接设备。实机长测会打开视频窗口约五分钟。

~~~powershell
$py = '.\tobii_lab\Scripts\python.exe'
$env:PYTHONPATH = "$(Resolve-Path src);$PWD"
$env:PYTHONUTF8 = "1"
& $py tools/probe_tobii.py
& $py -m pytest tests/test_coords.py tests/test_clock.py tests/test_bids_io.py -q
& $py tests/test_bids_io.py
& $py tools/check_playback.py --hardware --post --analysis
& $py -m pytest tests/test_heatmap.py tests/test_compositor.py -q
& $py tests/test_end_to_end_mock.py
& $py -m pytest tests/ -q
& $py tools/hardware_soak.py
$root = (Get-ChildItem data/M5-* -Filter soak.json -Recurse | Sort-Object LastWriteTime | Select-Object -Last 1).DirectoryName
& $py tools/check_long_export.py $root
.\build_exe.ps1
.\tools\check_package.ps1 -Scale 1 -Hardware
.\tools\check_package.ps1 -Scale 1.25
.\tools\check_package.ps1 -Scale 1.5
~~~

无设备时跳过硬件探测、实机长测和依赖长测的导出命令，并省略 --hardware 和 -Hardware。普通 pytest 使用 Mock 和合成样本。
