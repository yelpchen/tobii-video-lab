# TobiiVideoLab

当前阶段为 M0。工具通过 ctypes 调用系统安装的 Windows x64 Tobii Stream Engine 4.25.0.3。无需复制 DLL，不修改采样设置或校准数据。

## 在项目根目录运行

使用 PowerShell 和 uv。环境位于项目内的 tobii_lab 目录，解释器来自 uv 独立运行时。

```powershell
$env:UV_PROJECT_ENVIRONMENT = 'tobii_lab'
uv sync --locked --managed-python --python 3.11
uv pip check --python .\tobii_lab\Scripts\python.exe
.\tobii_lab\Scripts\python.exe -X utf8 -m pytest -q
.\tobii_lab\Scripts\python.exe -X utf8 tools\probe_tobii.py
```

多台设备时使用 `--serial <序列号>`。默认报告 `hardware_probe.json` 保存设备标识和少量实采样例，仅留在本机。下次探测会替换该文件，可用 `--output <路径>` 另存。失败时退出码为 1，请检查报告中的错误与服务状态。

## 解读报告

- `stream_supported` 为本机随驱动安装的托管接口所列 13 个公开流的能力查询。值为 null 表示查询失败。独立的 `subscriptions` 记录存储用途下的实际订阅结果。未订阅原始相机图像，未尝试写入校准。
- `measurements` 为 3 秒内收到的回调统计。周期流的 `measured_hz` 用首末时间戳间的间隔数除以时长，`median_interval_hz` 用相邻正间隔中位数求倒数。在场状态按事件处理。样例优先取第一个有效值。
- 有效率使用驱动有效标记和有限数值。双眼位置至少一眼有效，头姿要求位置及三轴旋转均有效。在场状态以已知状态计有效。归一化注视点保留屏外值，`on_screen_ratio_of_valid` 单列有效点中位于屏内的比例。
- 仅当 `gaze_data` 订阅成功且实际收到正值、有限、标记有效的直径时才启用瞳孔数据。JSON 中缺失的测量值为 null。
- `display_area_mm` 的第四角为依据三角点推算的平行四边形顶点，宽高取三维距离。
