# GuitarTap · 吉他六线谱跟练

GuitarTap 是本地六线谱播放器，不负责自动从视频识别音符。制谱工具或 Codex 按格式生成一份 `.guitartap`，播放器导入后就能跟练，不需要为每首歌重做网页。播放器不需要账户、不调用 AI，也不会上传你选的原声。

## 下载和使用

1. [下载最新 Windows 64 位便携版](https://github.com/Gumiku39/Guitar-Tap/releases/latest)。请选带 `Windows-x64` 的 ZIP，不要选 GitHub 自动生成的 `Source code`。
2. **全部解压**后双击 `GuitarTap.cmd`，不要在 ZIP 预览里直接运行。便携包带了 Python，系统需要 Edge 或 Chrome。退出时关闭播放器窗口和启动它的控制台。
3. 左侧选曲。点小节或音符跳转，空格播放/暂停；可切换轨道、设 0.65 倍慢放或循环两小节。私人谱不必上传 GitHub。
4. 如需对照原声，在播放器里选择本机音频或视频，再用「原声偏移」对齐。原声不写入谱包，重开时需重新选择。

### 把谱包放在软件旁边（1.0.2 起）

把 `.guitartap` 文件放在**解压后的 `GuitarTap.cmd` 同一个目录**，不要放进 `runtime/`，也不用再解压谱包。重新开软件就会出现在左侧曲库；软件已开着时点「刷新」。同目录的谱包只在本机读取，不上传；移走文件再刷新，就会从这组曲目中消失。保留原本的「本地导入练习包」，也可以从其他目录导入。

打开后会自动同步 GitHub 曲库，也可点「刷新」。断网时仍可使用已缓存的曲目或内置示例；同步失败不会清除可用缓存。1.0.1 起，曲库刷新不再依赖 GitHub REST API，无需登录或配置令牌。缓存位于 `%LOCALAPPDATA%\GuitarTap`。程序只在本机 `127.0.0.1` 提供播放页面。

## 协作者：制作和提交新谱

1. 先读[谱包规范与制谱提示](docs/FORMAT.md)，参考 `library/songs/` 的原创示例。交付物是一份 `.guitartap`：根目录的 `score.json`，加每轨一份合成试听 WAV。听不清的地方标为「推定」，不要当作确认的音符。
2. 先把谱包与 `GuitarTap.cmd` 放在同一目录打开，或者用「本地导入练习包」，核对拍号、小节、分轨及试听对齐。**不要**将原始录音、视频或未获授权的谱面放进公开仓库。
3. 在仓库根目录执行 `python tools/stage_package.py "路径/曲名.guitartap"`。脚本校验谱包、计算 SHA-256，并更新 `library/index.json` 和 `library/songs/<id>/<revision>.guitartap`；它不会推送。修订同一首歌时保留原 ID、增加 revision，不覆盖旧包。
4. 将**新谱包和索引一起提交**，可开一个 PR 供复核。合入 `main` 后，在播放器点「刷新」，确认显示正确版本且能打开。只想个人使用的谱到第 2 步即可。

## 协作者：修改播放器

- 从源码启动：安装 Python 3.10 或更新版本，在仓库根目录运行 `python guitartap.py`。只启本地服务可加 `--no-browser`。
- 文件分工：`guitartap.py` 负责服务、验证和缓存；`ui/` 是界面和跟练逻辑；`library/` 是曲库；`tools/` 是制谱入库工具。
- 核心回归：`python -m unittest discover -s tests -p "test_*.py"`。界面改动另外检查导入、播放、变速、循环，以及断网重开；不要在真实曲库上运行会重建示例索引的 `tools/make_examples.py`。
- 详见[验收要求](docs/ACCEPTANCE.md)与[已验证范围](docs/VERIFICATION.md)。跟练功能已在 Chromium 测试；已确认 1.0.0 能在 Windows 实机打开；1.0.2 的同步和同目录读取仍待 Windows 实机复验。
