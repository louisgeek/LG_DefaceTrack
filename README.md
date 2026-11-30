# LG_DefaceTrack — 视频人脸打码（逐帧不漏）

基于 deface 改造，漏检帧自动复用上一帧位置补打。

## deface_track.py

给 deface 打补丁。deface 每帧独立检测，侧脸、遮挡、快速运动的帧检不到脸就会漏打；这个脚本在「检测→打码」之间插一层跟踪：检到脸就更新位置，检不到就沿用上一帧的框继续打，连续漏检超过 `--max-miss` 才放弃。deface 原有功能（保留音轨、各种遮罩、批量处理）全部保留。

三个 bat 只是把这个脚本的常用参数封装好，拖拽即可用。

## 安装
```powershell
# 1. 安装 deface
python -m pip install deface -i https://pypi.tuna.tsinghua.edu.cn/simple
python -m pip show deface

# 2. 查显卡 → 装对应加速包（二选一，先卸载已有的）
Get-CimInstance Win32_VideoController | Select-Object Name
python -m pip uninstall -y onnxruntime onnxruntime-gpu onnxruntime-directml

# NVIDIA 卡：还需先装系统 CUDA 12.8+ 和 cuDNN 9，否则会静默退回 CPU
python -m pip install onnxruntime-gpu

# AMD / Intel 卡：无需额外系统依赖
python -m pip install onnxruntime-directml

# 3. 验证（有 DmlExecutionProvider / CUDAExecutionProvider 即装对了）
python -c "import onnxruntime; print(onnxruntime.get_available_providers())"
# 真正跑起来看脚本输出的 "Running on xxx"
```

## 使用

视频拖到对应的 bat 上，输出同目录 `原名_anonymized.mp4`。

| 文件 | 场景 |
|---|---|
| `run_fixed.bat` | 摄像头不动 |
| `run_moving.bat` | 监控镜头会转、会晃 |
| `run_cut.bat` | 视频剪辑多、频繁切换 |

## 调整

三个版本只在下面两个参数上有区别（在 bat 最后一行命令里改）：

- `--thresh` 有帧没打上就调低（0.05），误检太多就调高（0.15）
- `--max-miss` 补框维持帧数，镜头动/剪辑多要小，固定机位可以大

打码方式在 `--replacewith` 改：`mosaic` 马赛克、`solid` 黑框、`blur` 模糊。

4K 太慢就在最后加 `--scale 1920x1080`。

想自己传参数不用改 bat，直接命令行跑：

```powershell
python deface_track.py input.mp4 --keep-audio --replacewith mosaic --mosaicsize 16 --mask-scale 1.4 --thresh 0.15 --max-miss 5
```
