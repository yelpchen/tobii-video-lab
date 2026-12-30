# TobiiVideoLab

Windows x64 视频眼动采集与分析工具。提供实机、Mock 合成和鼠标三种输入。设备与录制数据均保存在本机。

## 启动

在 Windows 中双击 **dist\TobiiVideoLab\TobiiVideoLab.exe**。便携包请先完整解压，保留同级的 _internal 文件夹。打包版无需 Python、Conda、Git 或外部 ffmpeg。桌面默认使用 Mock 合成轨迹。实机模式动态加载系统 Tobii EyeX 安装目录下经验证的 4.25.0.3 x64 DLL。没有该 DLL 时可继续使用 Mock。

## 完成一次实验

1. **设备检查**　选择采集后端，点击「连接设备」。先检查在场状态、采样率、有效率、眼距和头姿。使用实机时将程序放在眼动仪绑定的屏幕上，整个采集过程保持同一台显示器。用「5 点验证」或「9 点验证」逐点注视圆心，Esc 退出。验证测量平均偏差和点内 RMS 离散度，不写入设备。原生校准请在 Tobii Experience 中完成。
2. **实验采集**　选择视频和可写的数据集根目录，输入 sub-01、ses-01、task-stim01 等标识。标识后缀仅支持英文字母和数字。每次录制使用唯一组合，相同任务须绑定相同视频。视频引用源文件并保存 SHA256。选择「开始录制」会从头播放。可暂停、继续、拖动进度，或启用注视点。按 S 开始时段，按 E 结束。输入备注时请使用标记按钮，双击列表项可重命名。停止后等待压缩、校验与质检摘要完成。
3. **回放与热图**　默认载入刚完成的记录，也可载入其他数据集根目录。源文件移动后按提示定位，程序会校验哈希。色带标示有效率，竖线标示事件。选择时段、拖动色带或按 I / O 设置范围。选择带宽、权重、背景和颜色后预览与导出。缺少真实眼距时请选择 px 带宽。没有落在视频内的有效样本时不生成热图。
4. **视频合成**　叠加气泡、波纹、轨迹、热力图和状态信息。热图窗口和尾迹设为零即可关闭。选择整段或回放选区并合成。视频用 libx264、yuv420p 和 CRF 20 编码，映射源音轨并转为 AAC。奇数边长在右侧或下侧补一像素。完成前取消不会替换已有成品。
5. **科研分析**　先载入回放记录。在预览帧上点击矩形两角或按顺序点击多边形顶点，设置名称和生效窗口后保存。移动到后续时刻，以相同顺序绘制等量顶点并添加关键帧，可在顶点间进行线性插值。切换到「事件与统计」选择 I-VT 或 I-DT，生成分析报告。批量比较按同任务、同视频、同后端筛选两种条件。配对分析按被试编号取交集，独立样本分析需要实验设计满足独立性。

## 数据与恢复

- 原始表位于 sub-*/ses-*/eyetrack/。注视、头姿和可用的瞳孔数据为 UTF-8 TSV gzip 加同名 JSON。事件为未压缩 TSV。缺失值为 n/a。目录采用 BIDS 1.10.0 风格及项目自定义眼动扩展。默认仅引用视频，搬迁时一并保存刺激文件。
- 录制线程约每 0.5 秒 flush 和 fsync。结束后用临时成品压缩并回读 CRC、行数与 SHA256，再原子替换和更新元数据。强制退出后，重启或重新选择目录会检查 .tsv.tmp。请在没有其他实例写入该数据集时恢复。仅恢复已经落盘的完整行，末尾不完整行会舍弃。恢复结果标记 Recovered。未落盘样本、尚未结束的标记和内存中的完整时钟锚点可能无法恢复。
- 时钟文件保留播放、暂停、跳转和帧锚点。坐标原点位于绑定显示器左上角，右、下为正。VideoRectScreenPx 为起始物理像素矩形，每行另存当时的 x、y、宽、高。视角相对视频中心，视距采用有效眼原点 Z 的平均值。播放时间以呈现锚点分段插值，暂停时为空。可变帧率素材输出按源平均帧率重采样，精确逐帧实验建议使用恒定帧率素材。
- derivatives/segments/ 保存时段，derivatives/aoi/ 保存区域，derivatives/eyetrack/ 保存筛选轨迹、事件、QC 和 Pro Lab 风格 TSV，derivatives/visualizations/ 保存合成视频、热图、图表和独立 HTML。重复生成同名派生物会替换上一次结果。原始表保留不变。
- 缺失间隙仅表示 inferred_missing_gap。有效率和在视频内的比例分开统计。AOI 以注视起点对应的区域和注视质心归属，重叠时按列表顺序取首个匹配，Hit Rate 为窗口内命中注视数占比。SGE 和 GTE 使用 8×6 网格。双条件差异使用每人归一化后求均值，NSS 用条件 B 的位置对条件 A 密度评分。统计量不可估时显示 n/a。
- 公开流能力与真实订阅权限分别保存。高级流拒绝授权时跳过，瞳孔仅在订阅成功且收到有效正值时写入。Pro Lab 风格表不会从双眼原点推断单眼视线有效性。正式使用前自行确认设备、SDK 的适用许可与参与者授权。
- 启动错误日志位于 %LOCALAPPDATA%\TobiiVideoLab\application.log。硬件报告和数据集可能包含设备序列号、参与者信息、样例坐标和本机视频路径，请单独保管。

## 开发与硬件探测

在仓库根目录运行 PowerShell。独立解释器和包全部使用 uv 管理的 tobii_lab 环境。

~~~powershell
$env:UV_PROJECT_ENVIRONMENT = 'tobii_lab'
uv sync --locked --managed-python --python 3.11
uv pip check --python .\tobii_lab\Scripts\python.exe
.\tobii_lab\Scripts\python.exe -X utf8 tools\probe_tobii.py
.\run.ps1
~~~

多台设备探测用 --serial 指定序列号。默认探测 3 秒，可用 --output 另存。hardware_probe.json 只留在本机。stream_supported 包含 13 个公开流，null 表示未能查询。subscriptions 记录实际订阅结果。measured_hz 按首末时间戳间的间隔数除以时长，median_interval_hz 使用相邻正间隔的中位数。user_presence 按事件处理。若枚举失败，报告附服务状态和排查建议。

## 打包与验收

~~~powershell
.\build_exe.ps1
.\tools\check_package.ps1
~~~

PyInstaller 使用 onedir，重建时替换同名输出目录。请勿将数据保存到 dist 或 build。测试脚本在独立工作目录中清除 Python、Conda 与开发工具环境变量并启动成品，使用 Mock 操作真实 Qt 窗口。详见 [验收记录](VALIDATION.md)。
