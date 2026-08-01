# WebUI：从比赛视频中直接取帧作为球场模板图

## 背景 / 问题

WebUI（`webui/app.py`）现在要求用户上传比赛视频后，还要**额外**准备并上传一张单独的球场模板图片（`template_input`，`gr.File`），用来跑球场四角点检测（`detect_court` → `prepare_court` → `resolve_court_corners`）。这张模板图本质上就是视频里某一帧的截图（参考 `templates/demo.png` 就是从 `videos/demo.mp4` 里截的），但目前用户得自己用播放器截图、存文件、再上传，多了一步没必要的手动操作。

## 目标

上传视频后，直接在 WebUI 里播放/暂停找到一帧清晰、稳定机位的画面，一键用这一帧去检测球场，不用再离开浏览器去截图。同时保留"手动上传图片模板"这条老路径，两者共存、可切换。

## 设计

### 组件改动

- `video_input`：由 `gr.File(file_types=["video"])` 改为 `gr.Video()`。原生 `<video>` 播放器自带播放/暂停/拖进度条，浏览器能解码的编码格式（常见 H.264 mp4）可以直接预览播放，不需要额外重新编码这一步（现有的 `_reencode_for_browser` 只用于*分析完成后*的输出视频，跟这里的输入预览无关）。
- Step 1（球场检测）区域用 `gr.Tabs()` 包两个 `gr.Tab`：
  1. **"从视频取帧"**（默认激活 tab）：不需要重新上传，直接复用 `video_input` 已经加载的视频做预览播放。给这个 `gr.Video` 一个固定 `elem_id`（如 `court-video-player`），方便 JS 定位。
  2. **"上传图片模板"**：保留原来的 `gr.File(file_types=["image"])` 上传控件，逻辑不变。
- 新增隐藏状态：
  - `current_time_box = gr.Number(visible=False)`：存视频播放器当前播放到的秒数。
  - `active_source_state = gr.State("video")`：记录当前激活的是哪个 tab（`"video"` 或 `"image"`），通过 `Tab.select()` 事件在两个 tab 上分别写入。
  - `resolved_template_path = gr.State(None)`：统一存"最终用于球场检测/分析的图片文件路径"，不管这张图片来自抓帧还是上传。
- Step 1 只保留**一个**"检测球场"按钮（沿用现有 `detect_btn`），点击时的事件链：
  1. `js=` 前置步骤：读 `document.querySelector('#court-video-player video').currentTime`，写入 `current_time_box`（仅在 `active_source_state == "video"` 时这个值才有意义，但每次都读取无副作用）。
  2. `.then()` 调用 Python 分流函数 `resolve_template_source(active_source, video_path, timestamp, template_file)`：
     - `active_source == "video"`：用 `cv2.VideoCapture(video_path)` + `cap.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000)` 抓一帧，存成图片文件（临时目录，如 `tempfile.mkdtemp()` 下的 `court_frame.png`），返回该路径。
     - `active_source == "image"`：直接返回 `template_file` 路径。
     - 返回值写入 `resolved_template_path` state。
  3. `.then()` 调用现有的 `detect_court`（改造成吃 `resolved_template_path` 而不是 `template_input`），跑自动球场检测，更新预览图和 `corners_state`。

### 下游改动

以下函数目前直接读 `template_input`（上传控件）的路径，要改成读 `resolved_template_path` state：

- `detect_court`
- `on_court_image_select` / `apply_manual_corners`（手动点 4 角点标注）
- `run_full_analysis`（跑最终分析，`template_path` 参数）

### 数据流小结

```
上传视频 ──► gr.Video 预览（可播放/暂停/拖进度条）
                │
                ▼
        [从视频取帧] tab（默认） ←──► [上传图片模板] tab
                │                              │
        读 currentTime + 抓帧              直接用上传的文件
                │                              │
                └──────────► resolved_template_path (State) ◄──┘
                                    │
                                    ▼
                    detect_court / 手动标注 / run_full_analysis
```

## 边界情况

- **"从视频取帧" tab 下还没上传视频就点检测**：报错提示"请先上传比赛视频"（复用 `gr.Error`）。
- **抓帧失败**（时间戳超出视频时长、`cap.read()` 返回 `False` 等）：报错提示"无法读取该帧，请重新拖动进度条选择"。
- **"上传图片模板" tab 下没上传图片就点检测**：复用现有报错文案，行为不变。
- 每次重新点击"检测球场"（不管来自哪个 tab），都重新走一遍 `resolve_template_source` + `detect_court`，`corners_state`/预览图按现有逻辑整体刷新，不做增量缓存。

## 不做的事（YAGNI）

- 不做"自动挑选最清晰/最稳定帧"之类的智能推荐，用户自己拖进度条找。
- 不改动手动四角点点击标注（`on_court_image_select`）的标注逻辑本身，只改它读图片的来源。
- 不给视频输入做格式转换/预处理，播放预览依赖浏览器原生解码能力，极少数罕见编码播放不了的情况本次不处理。

## 测试计划

- 上传一段视频，默认停在"从视频取帧" tab，播放几秒后暂停，点"检测球场"，确认抓到的帧和暂停画面一致，且能正常跑自动角点检测。
- 切到"上传图片模板" tab，上传一张图片，点"检测球场"，确认走的是老路径，行为和现在一致。
- 两个 tab 来回切换后再点检测，确认每次都用的是当前激活 tab 对应的图源（没有用错上一次的缓存）。
- 视频 tab 下不选时间点直接点检测（currentTime=0）、以及故意把进度条拖到视频末尾之后再点，确认边界情况不崩溃。
- 完整跑一次分析（`run_full_analysis`），确认用抓帧得到的模板图路径也能正常跑完整个分析流程并输出结果。
