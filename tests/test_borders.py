from __future__ import annotations

import numpy as np

from spark.app import build_parser, config_from_args
from spark.config import Config
from spark.hand_tracker import find_content_box


def _padded(w=640, h=480, box=(80, 90, 560, 390), value=40):
    img = np.zeros((h, w), np.uint8)
    x0, y0, x1, y1 = box
    img[y0:y1, x0:x1] = value
    return img


def test_finds_the_picture_inside_black_bars():
    assert find_content_box(_padded(), 12, 0.4) == (80, 90, 560, 390)


def test_no_bars_means_no_crop():
    assert find_content_box(np.full((480, 640), 50, np.uint8), 12, 0.4) is None


def test_a_dark_room_is_not_cropped_to_a_sliver():
    # Only a tiny bright spot: cropping to it would be wrong.
    assert find_content_box(_padded(box=(300, 200, 340, 240)), 12, 0.4) is None


def test_all_black_is_not_cropped():
    assert find_content_box(np.zeros((480, 640), np.uint8), 12, 0.4) is None


def test_crop_is_on_by_default_and_no_crop_turns_it_off():
    assert Config().crop_black_borders is True
    assert config_from_args(build_parser().parse_args(["--no-crop"])).crop_black_borders is False


def test_bad_border_settings_are_reported():
    errors = Config(border_probe_frames=0, border_min_fraction=0).validate()
    assert any("border_probe_frames" in e for e in errors)
    assert any("border_min_fraction" in e for e in errors)
