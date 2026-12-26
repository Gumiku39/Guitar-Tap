# Windows 桌面版 1.3.0

Windows x64、Python 3.13、Chrome。测试只使用示例包和本地生成的素材。

- `python -m unittest discover -s tests -p "test_*.py"` 检查曲库、旧谱兼容、媒体按曲目隔离、断点读取、导入失败保护和跨站请求拒绝。
- 安装 Python Playwright，设置 `GUITARTAP_CHROMIUM` 为浏览器路径，将 ffmpeg 加入 PATH。分别运行 `python tests/browser_check.py`、`python tests/browser_video.py` 和 `python tests/browser_notation.py`，检查点谱定位、分轨、慢放、循环、视频偏移恢复、浮窗和侧栏缩放。测试中的曲库同步使用受控响应。
- 便携包解压后运行 `./tests/desktop_check.ps1 -Folder '解压出的 GuitarTap 目录'`，检查独立窗口、本地页面响应、无控制台及退出清理。Chrome 已通过，Edge 未单独实测。未覆盖 8 GiB 极限文件和全部视频编码。

# 首版验收 · 1.0.0
环境：Debian Linux、Python 3.12、Chromium 131。Windows x64 便携包已组装，未在 Windows 实机运行。独立窗口使用本机 Edge 或 Chrome，不属于 WinUI 原生控件。

| 场景 | 结果 |
| --- | --- |
| 内置原创曲 | 双轨《跨小节练习》r1/r2、单轨《单轨节奏练习》r1；包体、WAV 和索引哈希校验通过。 |
| 同步新曲、修订、曲库搜索 | 用可控的 GitHub 响应测试：r1 → r2 同 ID、第二首自动出现、曲名筛选；索引与包请求固定同一 SHA。应用实际网络配置指向原仓库。 |
| 断网重开 | 重启持久缓存后仍可读两首；未下载或新版中断时分别提示或使用缓存旧版本。 |
| 输入异常 | 无效索引、哈希不符、不支持版本、网页伪装及不合法本地文件被拒绝；旧练习不受影响。 |
| 六线谱 | 浏览器显示 6/8 → 4/4、速度变化、附点、休止、分组符杠、跨小节滑音和不重拨落点；音符与小节定位。 |
| 播放跟练 | Chromium 实际播放，测试 0.65× 音高保留设置、高/低/合奏静音状态、轨间时间差、两小节回跳和当前音频时间驱动光标。 |
| 本地原声和私有包 | 本地 WAV 切换保留小节位置；本地 .guitartap 导入并持久保存，错误包保留当前曲目。 |
| 仍待测试 | 已确认 1.0.0 在 Windows 实机打开；1.0.1 尚待 Windows 网络下复验，以真实录音/视频做主观试听仍待验收。 |

复跑：
- `python tests/test_library.py`
- `GUITARTAP_CHROMIUM=/path/to/chromium python tests/browser_check.py`（开发环境另装 Playwright，播放器本身不需要）

便携包只预装合成的原创测试曲，不附带真实录音。主分支中的索引与练习包应在同一次提交更新；播放器按同一 Git 提交读取并校验。缓存的索引与包都是数据，不执行包里任何页面或代码。

1.0.1 同步回归：模拟 GitHub REST API 返回 403 后，仍能通过公开 Git HTTPS 获取 main 提交 SHA、下载并验证曲库；另用实际 GitHub 曲库同步、打开曲目，并断网重开验证缓存。

1.0.2：覆盖同步过后断网首次点内置示例、刷新等待期间打开内置曲目、同目录 `.guitartap` 启动自动发现、坏文件跳过及移走后刷新。浏览器跟练回归通过；新版本仍待 Windows 实机复验。

1.1.0：用原创合成 WebM 在无外部请求的浏览器环境验证双向定位、偏移对齐、0.65× 音高保留、暂停、循环和适配窄窗口；同一测试还覆盖三轨任意组合、单听、音量、三个声音来源与静音视频跟随。开发机可运行 `GUITARTAP_CHROMIUM=/path/to/chromium python tests/browser_video.py`（需 FFmpeg、Playwright）。尚未在 Windows Edge 或用户自己的练习视频上复验。

1.2.0：新增原创《吉他技巧练习》用于核对连奏及演奏记号。开发机回归使用 `python -m unittest discover -s tests -p "test_*.py"`、`GUITARTAP_CHROMIUM=/path/to/chromium python tests/browser_notation.py`，保留旧版跟练和视频/多轨测试。Windows 新版本实机验收尚未完成。
