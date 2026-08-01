"""Standalone assertion checks for capture_frame_from_video / resolve_template_source.

Run directly: python webui/test_pipeline_frame_capture.py
(No pytest — this project has no test framework, keep it dependency-free.)
"""
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO_ROOT)

import cv2
import numpy as np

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


def test_capture_frame_at_different_timestamps_differ():
    path_a = capture_frame_from_video(VIDEO_PATH, 0.0)
    path_b = capture_frame_from_video(VIDEO_PATH, 5.0)
    img_a = cv2.imread(path_a)
    img_b = cv2.imread(path_b)
    assert not np.array_equal(img_a, img_b), "seeking to a different timestamp should produce a different frame"
    os.remove(path_a)
    os.remove(path_b)
    print("test_capture_frame_at_different_timestamps_differ: PASS")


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
    test_capture_frame_at_different_timestamps_differ()
    test_resolve_template_source_video_mode()
    test_resolve_template_source_image_mode()
    test_resolve_template_source_video_mode_without_video_raises()
    test_resolve_template_source_image_mode_without_file_raises()
    print("All tests passed.")
