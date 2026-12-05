from __future__ import annotations

from naniksa.app import build_parser, config_from_args
from naniksa.config import Config


def test_defaults_match_spec():
    c = Config()
    assert (c.pinch_on, c.pinch_off, c.pinch_reach) == (0.28, 0.38, 1.1)
    assert c.stable_frames == 3
    assert (c.box_x_min, c.box_x_max, c.box_y_min, c.box_y_max) == (0.15, 0.85, 0.10, 0.65)
    assert (c.min_cutoff, c.beta, c.d_cutoff) == (1.2, 0.01, 1.0)
    assert c.num_hands == 2
    assert c.model_url.startswith("https://")


def test_cli_overrides():
    args = build_parser().parse_args(
        ["--camera", "2", "--dry-run", "--no-preview", "--min-cutoff", "0.8", "--beta", "0.05"]
    )
    c = config_from_args(args)
    assert c.camera_index == 2 and c.dry_run and not c.show_preview
    assert (c.min_cutoff, c.beta) == (0.8, 0.05)


def test_overlay_draws_without_camera():
    import numpy as np

    from naniksa.app import OverlayInfo, draw_overlay
    from naniksa.hand_tracker import Hand

    frame = np.zeros((480, 640, 3), np.uint8)
    hand = Hand(tuple((0.5, 0.5) for _ in range(21)), "Right", 0.9)
    draw_overlay(frame, OverlayInfo(30.0, [hand], hand, "ok"), Config(), [(0, 1), (1, 2)])
    assert frame.any()
