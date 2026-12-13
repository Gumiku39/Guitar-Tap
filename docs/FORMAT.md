# GuitarTap 数据规范 v1
一个修订是一份 `.guitartap`（ZIP）。只允许根目录 UTF-8 `score.json` 和每轨一个 `audio/<轨道 ID>.wav`。不执行 HTML 或脚本。文件和解包体积各限 64 MiB。

## score.json
- `schemaVersion: 1`、`ppq: 960`、稳定的 `id`、整数 `revision`、`title`、`artist`、`sourceOffsetMs`（原声时间 = 谱面时间 + 偏移）。
- `measures`：`number` 从 1 连续编号；`numerator`、`denominator`、`bpm`（四分音符每分钟），可选 `section`。
- `tracks`：1–8 轨（1.1.0 起；旧播放器仅支持 1–2 条六线谱轨）。每轨必填 `id,name,audio`。六线谱轨用 `notation: "tab"` 或省略该字段，同时给出 `tuning,capo,events`。`tuning` 是从 1 弦到 6 弦的 MIDI 空弦音高，不含 capo。试听为单/双声道 16-bit PCM WAV，8–48 kHz；起点、结束均与总谱时间一致，留足前置静音。界面视包内音频为合成试听，不要放用户原录音、视频或外部伴奏；这些由使用者在播放器本机选取。
- 钢琴、鼓等只作为混音分轨时，写 `notation: "audio"`，省略 `tuning,capo,events`。至少保留一条六线谱轨。纯音频轨在混音面板可选，不画六线谱。所有 WAV 包括伴奏轨都须同起同止，包仍限制 64 MiB。
- `events`：每个列写 `bar,tick,duration,value,dots,notes`。小节内 tick 从 0 开始。`value` 是基本音符时值分母，例如八分音符写 8；`duration` 是含附点的实际记谱 tick，720 表示一个附点八分。所有小节逐列填满，`notes: []` 表示休止。同列多个和弦音只占一次时值。可用字符串 `beam` 标记同组符杠。
- `notes` 中每个音写 `string,fret,attack`。滑音/延音的起音可写 `technique: "slide"` 或 `"tie"` 和 `to: {bar,tick,fret}`。1.2.0 起也支持 `"hammer-on"`（击弦，上行）和 `"pull-off"`（勾弦，下行），这两种必须有 `to`。终点必须是其后的同弦指定品位，`attack: false`；延音始末品位相同。试听需体现连奏，落点不重新触弦。
- 1.2.0 起，一个音可附加 `articulations` 数组（无则省略）：`dead`（× 死音）、`palm-mute`（P.M. 掌根闷音）、`let-ring`（保留余音）、`vibrato`（揉弦）、`harmonic`（自然泛音）、`artificial-harmonic`（人工泛音）、`bend`（推弦）、`release`（推弦回落）、`tap`（点弦）、`staccato`（顿音）、`accent`（重音）、`tremolo`（快速连续拨弦）、`ghost`（幽灵音）。`bendSemitones` 只在推弦或回落时可填，范围 1–6 半音，默认 2。死音仍填占位 fret（例如 0），画谱显示 ×；不重复同一记号。
- 不根据合成音色猜演奏记号；有把握再写。播放使用包内合成 WAV，请制谱方在渲染音频时体现记号；播放器不会在播放时根据记号重新合成。本版普通旧谱兼容；含 H/P 的新包需要 1.2.0，旧界面即便能打开也不会显示新增记号。
- `annotations`：可选，`{firstBar,lastBar,kind,text}`，kind 为 `transcribed`（听写）、`inferred`（推定）或 `arranged`（另配）。不要把推定写成确认。

## 曲库
`library/index.json` 的根为 `{schemaVersion:1,songs:[...]}`；条目含 `id,title,artist,revision,path,bytes,sha256`。id 小写英数短横线，path 为 `library/songs/<id>/<revision>.guitartap`。提高 revision，不覆盖旧包。播放器按同一 Git 提交下载索引和包。

## 给制谱的 Codex
打开仓库内原创样例，按本规范输出一个新的 .guitartap。先确认素材归属；用户原始音频/视频或未经授权谱面不得提交公开仓库。运行 `python tools/stage_package.py 路径.guitartap` 校验并更新本地索引；用户授权发布后才一起提交包和索引。不要为单曲重做网页。

`python tools/make_examples.py` 会重建仓库提供的原创测试曲和示例索引；仅用于测试或打包，不要在已更新的真实曲库上运行。
