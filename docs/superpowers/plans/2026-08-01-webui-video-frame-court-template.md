# WebUI 视频取帧作为球场模板图 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 WebUI 用户上传比赛视频后，可以直接在页面里播放/暂停选一帧当球场模板图，不用再离开浏览器手动截图上传。

**Architecture:** `webui/pipeline.py` 新增两个不依赖 Gradio 的纯逻辑函数（抓帧 + 来源分流），`webui/app.py` 把 Step 1 的输入区改成 Tabs（"从视频取帧" / "上传图片模板"），点"检测球场"时先用一小段前端 JS 读视频播放器当前时间点，再交给后端分流函数解析出一张图片路径，写入一个统一的 `resolved_template_path` state，后面所有原本读"上传的模板图"的地方都改成读这个 state。

**Tech Stack:** Python 3.11, OpenCV (`cv2.VideoCapture`), Gradio 6.22（`gr.Tabs`/`gr.Tab`、`.click(js=...)` 前端钩子）。

## Global Constraints

- 不引入新的第三方依赖（`cv2`、`gradio` 都已经是项目现有依赖）。
- 不改动 `badminton_analysis/` 下的核心分析逻辑，改动全部限定在 `webui/` 目录。
- 项目没有 pytest 等测试框架，Task 1 的测试用不依赖任何框架的纯 `assert` 脚本、直接 `python xxx.py` 运行验证（跟项目现状一致，不要新增测试框架依赖）。
- 现有的球场标注/分析函数（`detect_court`、`on_court_image_select`、`apply_manual_corners`、`run_full_analysis`）函数体本身不需要改动，只改它们在 `.click()`/`.select()` 里接的输入来源。

---

### Task 1: `webui/pipeline.py` 新增抓帧 + 来源分流的纯逻辑函数

**Files:**
- Modify: `webui/pipeline.py`（在 `imread_safe` 之后、`_cleanup_old_outputs` 之前新增两个函数）
- Create: `webui/test_pipeline_frame_capture.py`（独立的 assert 测试脚本，直接 `python` 运行，不依赖 pytest）

**Interfaces:**
- Produces:
  - `capture_frame_from_video(video_path: str, timestamp: float) -> str` — 从视频里按秒数抓一帧，写成一张新的 PNG 临时文件，返回文件路径；读取失败时 `raise RuntimeError`。
  - `resolve_template_source(active_source: str, video_path, timestamp: float, template_file) -> str` — `active_source == "video"` 时调用 `capture_frame_from_video`；`active_source == "image"` 时直接返回 `template_file`；两种情况下必要输入缺失都 `raise RuntimeError`。
- Consumes: 无（这两个函数不依赖本任务之外的任何新代码）。

- [ ] **Step 1: 写测试脚本（先写测试，此时函数还不存在，预期导入失败）**

创建 `webui/test_pipeline_frame_capture.py`：

```python
"""Standalone assertion checks for capture_frame_from_video / resolve_template_source.

Run directly: python webui/test_pipeline_frame_capture.py
(No pytest — this project has no test framework, keep it dependency-free.)
"""
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO_ROOT)

import cv2

from webui.pipeline import capture_frame_from_video, resolve_template_source

VIDEO_PATH = os.path.join(_REPO_ROOT, "videos", "demo.mp4")


def test_capture_frame_from_video_returns_readable_image():
    out_path = capture_frame_from_video(VIDEO_PATH, 1.0)
    assert os.path.isfile(out_path), f"expected a file at {out_path}"
    img = cv2.imread(out_path)
    assert img is not None, "captured frame should be readable by cv2.imread"
    assert img.shape[0] > 0 and img.shape[1] > 0
    os.remove(out_path)
    print("test_capture_frame_from_video_returns_readable_image: PASS")


def test_capture_frame_from_video_bad_path_raises():
    try:
        capture_frame_from_video("/no/such/video.mp4", 1.0)
    except RuntimeError:
        print("test_capture_frame_from_video_bad_path_raises: PASS")
        return
    raise AssertionError("expected RuntimeError for a missing video file")


def test_capture_frame_from_video_default_timestamp_zero():
    out_path = capture_frame_from_video(VIDEO_PATH, 0.0)
    assert os.path.isfile(out_path)
    img = cv2.imread(out_path)
    assert img is not None
    os.remove(out_path)
    print("test_capture_frame_from_video_default_timestamp_zero: PASS")


def test_capture_frame_from_video_timestamp_past_end_raises():
    # demo.mp4 is ~14 seconds long; 9999s is far past the end of the video.
    try:
        capture_frame_from_video(VIDEO_PATH, 9999.0)
    except RuntimeError:
        print("test_capture_frame_from_video_timestamp_past_end_raises: PASS")
        return
    raise AssertionError("expected RuntimeError for a timestamp past the end of the video")


def test_resolve_template_source_video_mode():
    out_path = resolve_template_source("video", VIDEO_PATH, 1.0, None)
    assert os.path.isfile(out_path)
    os.remove(out_path)
    print("test_resolve_template_source_video_mode: PASS")


def test_resolve_template_source_image_mode():
    out_path = resolve_template_source("image", None, 0.0, VIDEO_PATH)
    assert out_path == VIDEO_PATH
    print("test_resolve_template_source_image_mode: PASS")


def test_resolve_template_source_video_mode_without_video_raises():
    try:
        resolve_template_source("video", None, 0.0, None)
    except RuntimeError:
        print("test_resolve_template_source_video_mode_without_video_raises: PASS")
        return
    raise AssertionError("expected RuntimeError when no video is uploaded")


def test_resolve_template_source_image_mode_without_file_raises():
    try:
        resolve_template_source("image", None, 0.0, None)
    except RuntimeError:
        print("test_resolve_template_source_image_mode_without_file_raises: PASS")
        return
    raise AssertionError("expected RuntimeError when no template image is uploaded")


if __name__ == "__main__":
    test_capture_frame_from_video_returns_readable_image()
    test_capture_frame_from_video_bad_path_raises()
    test_capture_frame_from_video_default_timestamp_zero()
    test_capture_frame_from_video_timestamp_past_end_raises()
    test_resolve_template_source_video_mode()
    test_resolve_template_source_image_mode()
    test_resolve_template_source_video_mode_without_video_raises()
    test_resolve_template_source_image_mode_without_file_raises()
    print("All tests passed.")
```

- [ ] **Step 2: 运行测试脚本，确认因为函数不存在而失败**

Run: `cd /Users/minhao/Projects/Good-Badminton && source .venv/bin/activate && python webui/test_pipeline_frame_capture.py`
Expected: `ImportError: cannot import name 'capture_frame_from_video' from 'webui.pipeline'`

- [ ] **Step 3: 在 `webui/pipeline.py` 里实现这两个函数**

在 `imread_safe` 函数（约第 22-31 行）之后，`_cleanup_old_outputs` 函数（约第 34 行）之前插入：

```python
def capture_frame_from_video(video_path, timestamp):
    """Grab a single frame from *video_path* at *timestamp* seconds.

    Returns the path to a newly written PNG file containing that frame.
    Raises RuntimeError if the video can't be opened or the frame can't be read.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, timestamp) * 1000)
    ret, frame = cap.read()
    cap.release()
    if not ret or frame is None:
        raise RuntimeError(f"Could not read a frame at {timestamp:.2f}s")

    fd, out_path = tempfile.mkstemp(suffix=".png", prefix="court_frame_")
    os.close(fd)
    cv2.imwrite(out_path, frame)
    return out_path


def resolve_template_source(active_source, video_path, timestamp, template_file):
    """Resolve which image file to use as the court template.

    Args:
        active_source: "video" or "image".
        video_path: Path to the uploaded match video (used when active_source == "video").
        timestamp: Playback position in seconds to capture (used when active_source == "video").
        template_file: Path to a manually uploaded template image (used when active_source == "image").

    Returns:
        Path to an image file on disk to use as the court template.
    """
    if active_source == "video":
        if not video_path:
            raise RuntimeError("Please upload a match video first.")
        return capture_frame_from_video(video_path, timestamp or 0.0)
    if active_source == "image":
        if not template_file:
            raise RuntimeError("Please upload a court template image first.")
        return template_file
    raise RuntimeError(f"Unknown template source: {active_source}")
```

在文件顶部的 `import` 区域（现有 `import os` 附近）加上 `import tempfile`。

- [ ] **Step 4: 再次运行测试脚本，确认全部通过**

Run: `cd /Users/minhao/Projects/Good-Badminton && source .venv/bin/activate && python webui/test_pipeline_frame_capture.py`
Expected: 依次打印 8 行 `... PASS`，最后一行 `All tests passed.`，退出码 0。

- [ ] **Step 5: Commit**

```bash
cd /Users/minhao/Projects/Good-Badminton
git add webui/pipeline.py webui/test_pipeline_frame_capture.py
git commit -m "feat: webui/pipeline 新增视频抓帧 + 模板来源分流函数

capture_frame_from_video 按秒数从视频里抓一帧存成图片文件；
resolve_template_source 根据当前激活的输入来源（视频/图片）
统一解析出一张可用作球场模板的图片路径。"
```

---

### Task 2: `webui/app.py` 接入 Tabs + 视频播放器取帧

**Files:**
- Modify: `webui/app.py`（导入、`_UI_TEXT`、`_switch_language`、`build_ui()` 全部涉及）

**Interfaces:**
- Consumes: `webui.pipeline.resolve_template_source`（Task 1 产出，签名同上）。
- Produces: 新增 Gradio 组件/状态供 Task 3 手动验证时使用 —— `active_source_state`（`gr.State`，值 `"video"`/`"image"`）、`resolved_template_path`（`gr.State`，值为图片文件路径或 `None`）、`current_time_box`（隐藏 `gr.Number`）、`video_input` 的 `elem_id="court-video-player"`。

- [ ] **Step 1: 顶部 import 加上 `resolve_template_source`**

`webui/app.py` 第 8 行现在是：

```python
from webui.pipeline import imread_safe, prepare_court, run_analysis
```

改成：

```python
from webui.pipeline import imread_safe, prepare_court, resolve_template_source, run_analysis
```

- [ ] **Step 2: 新增 `resolve_active_template` 包装函数**

在 `_bgr_to_rgb` 函数（约第 22-25 行）之后、`detect_court` 函数之前插入：

```python
def resolve_active_template(active_source, video_path, timestamp, template_file):
    """Resolve which image file to use for court detection: a captured video
    frame, or a manually uploaded template image. Raises gr.Error on failure
    so Gradio shows a user-facing message instead of a raw traceback."""
    try:
        return resolve_template_source(active_source, video_path, timestamp, template_file)
    except RuntimeError as exc:
        raise gr.Error(str(exc))
```

- [ ] **Step 3: 更新 `_UI_TEXT` 字典，加两个新 tab 标签、删掉不再使用的 `"inputs"` 键**

在 `_UI_TEXT["zh"]` 里，删除 `"inputs": "### 输入",` 这一行，加上：

```python
        "tab_video": "从视频取帧",
        "tab_image": "上传图片模板",
```

（放在 `"template": "球场模板图像",` 之后即可）

在 `_UI_TEXT["en"]` 里同样删除 `"inputs": "### Inputs",`，加上：

```python
        "tab_video": "From Video Frame",
        "tab_image": "Upload Template Image",
```

- [ ] **Step 4: 重写 `_switch_language` 函数，匹配新的组件顺序**

整个函数替换为：

```python
def _switch_language(lang):
    t = _UI_TEXT.get(lang, _UI_TEXT["zh"])
    return [
        gr.update(value=t["title"]),
        gr.update(value=t["settings"]),
        gr.update(label=t["pose_family"]),
        gr.update(label=t["pose_mode"]),
        gr.update(label=t["audio"]),
        gr.update(label=t["advanced"]),
        gr.update(label=t["skeletons"]),
        gr.update(label=t["player_traj"]),
        gr.update(label=t["court_traj"]),
        gr.update(label=t["shuttle_traj"]),
        gr.update(label=t["player_stats"]),
        gr.update(label=t["pose_roi"]),
        gr.update(label=t["viz_positions"]),
        gr.update(label=t["yolo_pose_path"]),
        gr.update(label=t["ball_path"]),
        gr.update(value=t["step1"]),
        gr.update(label=t["tab_video"]),
        gr.update(label=t["tab_image"]),
        gr.update(label=t["video"]),
        gr.update(label=t["template"]),
        gr.update(value=t["detect_btn"]),
        gr.update(label=t["court_preview"]),
        gr.update(label=t["corner_status"]),
        gr.update(value=t["apply_btn"]),
        gr.update(value=t["step2"]),
        gr.update(value=t["run_btn"]),
        gr.update(value=t["results"]),
        gr.update(label=t["out_video"]),
        gr.update(label=t["out_gallery"]),
        gr.update(label=t["out_metadata"]),
        gr.update(label=t["out_detections"]),
    ]
```

- [ ] **Step 5: 重写 `build_ui()`**

整个函数替换为：

```python
def build_ui():
    t = _UI_TEXT["zh"]

    with gr.Blocks(
        title="Good Badminton — AI Badminton Analysis",
    ) as demo:
        md_title = gr.Markdown(t["title"])

        corners_state = gr.State(value=None)
        click_corners_state = gr.State(value=[])
        active_source_state = gr.State(value="video")
        resolved_template_path = gr.State(value=None)
        current_time_box = gr.Number(value=0, visible=False)

        with gr.Row():
            with gr.Column(scale=1):
                md_settings = gr.Markdown(t["settings"])
                pose_family = gr.Dropdown(
                    choices=["yolo-pose", "rtmpose", "rtmo"],
                    value="yolo-pose", label=t["pose_family"],
                )
                pose_mode = gr.Dropdown(
                    choices=["lightweight", "balanced", "performance"],
                    value="balanced", label=t["pose_mode"],
                )
                language = gr.Radio(
                    choices=[("中文", "zh"), ("English", "en")],
                    value="zh", label=t["language"],
                )
                audio = gr.Checkbox(value=True, label=t["audio"])

                with gr.Accordion(t["advanced"], open=False) as adv_accordion:
                    show_skeletons = gr.Checkbox(value=True, label=t["skeletons"])
                    show_player_trajectories = gr.Checkbox(value=True, label=t["player_traj"])
                    show_court_trajectory = gr.Checkbox(value=True, label=t["court_traj"])
                    show_shuttlecock_trajectory = gr.Checkbox(value=True, label=t["shuttle_traj"])
                    show_player_stats = gr.Checkbox(value=True, label=t["player_stats"])
                    show_pose_roi = gr.Checkbox(value=True, label=t["pose_roi"])
                    visualize_positions = gr.Checkbox(value=True, label=t["viz_positions"])
                    yolo_pose_model = gr.Textbox(value="weights/yolo11n-pose.pt", label=t["yolo_pose_path"])
                    ball_model = gr.Textbox(value="weights/yolo11s-ball.pt", label=t["ball_path"])

            with gr.Column(scale=2):
                md_step1 = gr.Markdown(t["step1"])
                with gr.Tabs() as source_tabs:
                    with gr.Tab(t["tab_video"]) as tab_video:
                        video_input = gr.Video(label=t["video"], elem_id="court-video-player")
                    with gr.Tab(t["tab_image"]) as tab_image:
                        template_input = gr.File(label=t["template"], file_types=["image"])

                detect_btn = gr.Button(t["detect_btn"], variant="primary")
                court_image = gr.Image(label=t["court_preview"], interactive=False, type="numpy")
                corner_status = gr.Textbox(label=t["corner_status"], interactive=False, value=t["corner_none"])
                apply_btn = gr.Button(t["apply_btn"], variant="secondary")

                md_step2 = gr.Markdown(t["step2"])
                run_btn = gr.Button(t["run_btn"], variant="primary")

                md_results = gr.Markdown(t["results"])
                output_video = gr.Video(label=t["out_video"])
                output_gallery = gr.Gallery(label=t["out_gallery"], columns=2, height="auto")
                output_metadata = gr.JSON(label=t["out_metadata"])
                output_detections = gr.File(label=t["out_detections"])

        tab_video.select(fn=lambda: "video", inputs=None, outputs=[active_source_state])
        tab_image.select(fn=lambda: "image", inputs=None, outputs=[active_source_state])

        lang_outputs = [
            md_title, md_settings, pose_family, pose_mode, audio, adv_accordion,
            show_skeletons, show_player_trajectories, show_court_trajectory,
            show_shuttlecock_trajectory, show_player_stats, show_pose_roi,
            visualize_positions, yolo_pose_model, ball_model,
            md_step1, tab_video, tab_image, video_input, template_input,
            detect_btn, court_image, corner_status, apply_btn,
            md_step2, run_btn, md_results,
            output_video, output_gallery, output_metadata, output_detections,
        ]
        language.change(fn=_switch_language, inputs=[language], outputs=lang_outputs)

        detect_btn.click(
            fn=None,
            inputs=None,
            outputs=[current_time_box],
            js="() => { const el = document.querySelector('#court-video-player video'); "
               "return [el ? el.currentTime : 0]; }",
        ).then(
            fn=resolve_active_template,
            inputs=[active_source_state, video_input, current_time_box, template_input],
            outputs=[resolved_template_path],
        ).then(
            fn=detect_court,
            inputs=[resolved_template_path],
            outputs=[court_image, corners_state],
        ).then(
            fn=lambda c, lang: _UI_TEXT.get(lang, _UI_TEXT["zh"])["auto_ok"].format(len(c)) if c
               else _UI_TEXT.get(lang, _UI_TEXT["zh"])["auto_fail"],
            inputs=[corners_state, language],
            outputs=[corner_status],
        )

        court_image.select(
            fn=on_court_image_select,
            inputs=[click_corners_state, resolved_template_path],
            outputs=[court_image, click_corners_state, corners_state, corner_status],
        )

        apply_btn.click(
            fn=apply_manual_corners,
            inputs=[resolved_template_path, click_corners_state],
            outputs=[court_image, corners_state],
        ).then(
            fn=lambda c, lang: _UI_TEXT.get(lang, _UI_TEXT["zh"])["manual_ok"].format(len(c)) if c
               else _UI_TEXT.get(lang, _UI_TEXT["zh"])["manual_fail"],
            inputs=[corners_state, language],
            outputs=[corner_status],
        )

        run_btn.click(
            fn=run_full_analysis,
            inputs=[
                video_input, resolved_template_path, corners_state,
                pose_family, pose_mode, language, audio,
                show_skeletons, show_player_trajectories,
                show_court_trajectory, show_shuttlecock_trajectory,
                show_player_stats, show_pose_roi, visualize_positions,
                yolo_pose_model, ball_model,
            ],
            outputs=[output_video, output_gallery, output_metadata, output_detections],
        )

    return demo
```

注意：`detect_court`、`on_court_image_select`、`apply_manual_corners`、`run_full_analysis` 这四个函数本身的代码**不用改**——它们的参数名还是叫 `template_file`，只是现在接的线（`inputs=[...]`）从 `template_input` 换成了 `resolved_template_path`。

- [ ] **Step 6: 语法检查**

Run: `cd /Users/minhao/Projects/Good-Badminton && source .venv/bin/activate && python -c "import ast; ast.parse(open('webui/app.py').read())"`
Expected: 无输出、无报错（说明文件语法合法）。

- [ ] **Step 7: 启动 WebUI，人工验证 Tabs 切换和检测流程**

Run（后台启动）: `cd /Users/minhao/Projects/Good-Badminton && source .venv/bin/activate && python -m webui.app`

等服务起来后（`curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:7860` 应该输出 `200`），在浏览器打开 `http://127.0.0.1:7860`，依次验证：

1. Step 1 默认显示"从视频取帧" tab，里面是一个视频播放器（还没上传视频前是空的）。
2. 用 `videos/demo.mp4` 上传视频，播放器里能正常播放。
3. 播放几秒后暂停，点击"检测球场"，确认下方出现球场检测预览图（球场线叠加），"角点状态"文字显示检测到的角点数。
4. 切到"上传图片模板" tab，上传 `templates/demo.png`，点击"检测球场"，确认走的是老流程、同样能正常检测出角点（验证没把老路径弄坏）。
5. 切回"从视频取帧" tab，再点一次"检测球场"，确认用的还是视频帧这条路径（不会残留上一次图片 tab 的结果）。
6. 如果自动检测角点看起来不对，在预览图上点 4 个角点，点"应用手动角点"，确认手动标注流程也正常工作。

如果第 3 步点"检测球场"后 `current_time_box`／抓帧看起来一直是视频开头那一帧（不管暂停在哪都一样)，说明 JS 选择器没找到 `<video>` 标签：打开浏览器开发者工具，在 Elements 面板搜索 `court-video-player`，确认这个 id 挂在了 `<video>` 标签本身还是外层的 div 上，按实际情况调整 Step 5 里 `js` 字符串的选择器（多数情况下 Gradio 会把 `elem_id` 加在包裹 `<video>` 的容器 div 上，所以用子孙选择器 `#court-video-player video` 通常是对的）。

- [ ] **Step 8: 关掉测试用的 WebUI 进程**

Run: 找到 `python -m webui.app` 的进程并 kill 掉（比如 `pkill -f "webui.app"`，确认没有误杀其他进程）。

- [ ] **Step 9: Commit**

```bash
cd /Users/minhao/Projects/Good-Badminton
git add webui/app.py
git commit -m "feat: webui 支持从视频里播放/暂停选帧作为球场模板图

Step 1 球场检测区域改成 Tabs：默认的\"从视频取帧\" tab 直接复用视频播放器，
点检测球场时用一段前端 JS 读播放器当前时间点，交给 resolve_active_template
抓一帧存成图片；\"上传图片模板\" tab 保留原来手动上传的老路径。两条路径
统一写入 resolved_template_path 这个 state，后面手动标注角点和跑分析
都改成读这个 state，不再依赖上传控件本身。"
```

---

### Task 3: 端到端验收——用视频帧模板跑一次完整分析

**Files:** 无代码改动，纯验证。

**Interfaces:**
- Consumes: Task 2 产出的完整 WebUI（`resolved_template_path` 能正确来自视频帧或图片两种来源）。

- [ ] **Step 1: 准备一个短测试片段（避免跑太久）**

Run:
```bash
cd /Users/minhao/Projects/Good-Badminton
/opt/homebrew/bin/ffmpeg -y -i videos/demo.mp4 -t 3 -c copy videos/_e2e_test_clip.mp4
```

- [ ] **Step 2: 启动 WebUI**

Run（后台）: `cd /Users/minhao/Projects/Good-Badminton && source .venv/bin/activate && python -m webui.app`

确认 `curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:7860` 返回 `200`。

- [ ] **Step 3: 浏览器里走完整流程**

在浏览器打开 `http://127.0.0.1:7860`：

1. 上传 `videos/_e2e_test_clip.mp4`（Step 1 默认"从视频取帧" tab）。
2. 播放到 1-2 秒暂停，点"检测球场"，确认检测出 4 个角点。
3. 点"运行分析"，等待进度条跑完（3 秒短片，几十秒内应该能跑完）。
4. 确认"结果"区域出现标注视频（能播放）、热力图/散点图画廊、元数据 JSON、检测数据文件下载链接，四项都不为空。

- [ ] **Step 4: 清理测试产物**

Run:
```bash
cd /Users/minhao/Projects/Good-Badminton
rm -f videos/_e2e_test_clip.mp4
rm -rf outputs/webui__e2e_test_clip_*
pkill -f "webui.app"
```

- [ ] **Step 5: 确认工作区干净**

Run: `cd /Users/minhao/Projects/Good-Badminton && git status`
Expected: `nothing to commit, working tree clean`（Task 3 不产生代码改动，只是验收；如果验收中发现 bug，回到 Task 2 修复后重新走 Task 2 的 commit 流程，再重新执行 Task 3）。
