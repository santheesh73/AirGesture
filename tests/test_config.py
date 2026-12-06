from __future__ import annotations

from spark.app import build_parser, config_from_args
from spark.config import Config


def test_defaults_match_spec():
    c = Config()
    assert (c.pinch_on, c.pinch_off, c.pinch_reach) == (0.28, 0.38, 1.1)
    assert c.stable_frames == 3
    assert (c.box_x_min, c.box_x_max, c.box_y_min, c.box_y_max) == (0.15, 0.85, 0.25, 0.80)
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

    from spark.app import OverlayInfo, draw_overlay
    from spark.hand_tracker import Hand

    frame = np.zeros((480, 640, 3), np.uint8)
    hand = Hand(tuple((0.5, 0.5) for _ in range(21)), "Right", 0.9)
    draw_overlay(frame, OverlayInfo(30.0, [hand], hand, "ok"), Config(), [(0, 1), (1, 2)])
    assert frame.any()


# ------------------------------------------------------------- mini preview
def test_mini_preview_is_the_default_and_full_preview_flag_switches():
    from spark.app import build_parser, config_from_args

    assert Config().preview_mode == "mini"
    args = build_parser().parse_args(["--full-preview"])
    assert config_from_args(args).preview_mode == "full"


def test_mini_window_sits_in_bottom_right_and_keeps_aspect():
    from spark.app import mini_window_rect

    cfg = Config()
    x, y, w, h = mini_window_rect((1920, 1080), (640, 480), cfg)
    assert w == cfg.mini_width_px and h > round(cfg.mini_width_px * 480 / 640)
    assert x + w + cfg.mini_margin_px == 1920
    assert y + h + cfg.mini_bottom_px == 1080


def test_mini_window_never_goes_off_a_tiny_screen():
    from spark.app import mini_window_rect

    x, y, w, h = mini_window_rect((200, 100), (640, 480), Config())
    assert x >= 0 and y >= 0 and w <= 200


def test_bad_preview_settings_are_reported():
    errors = Config(preview_mode="huge", mini_width_px=10).validate()
    assert any("preview_mode" in e for e in errors)
    assert any("mini_width_px" in e for e in errors)


def test_compact_overlay_fits_a_long_label_in_the_mini_window():
    import numpy as np

    from spark.app import OverlayInfo, draw_overlay
    from spark.controller import State
    from spark.gestures import Gesture

    from spark.app import add_compact_bar

    frame = np.zeros((300, 400, 3), np.uint8)
    info = OverlayInfo(30.0, [], None, "multiple", Gesture.ROCK, State.ACTIVE, 0.5,
                       "hotkey:ctrl+shift+alt+t")
    draw_overlay(frame, info, Config(), [], compact=True)
    out = add_compact_bar(frame, info)
    # The bar is stacked above the picture: the camera image is untouched below it.
    assert out.shape[0] > 300 and out.shape[1] == 400
    assert (out[-300:] == frame).all()


def test_mini_window_can_sit_in_every_corner_and_c_cycles_them():
    from spark.app import build_parser, config_from_args, mini_window_rect, next_corner
    from spark.config import CORNERS

    cfg = Config()
    x, y, w, h = mini_window_rect((1920, 1080), (640, 480), cfg, "top-left")
    assert (x, y) == (cfg.mini_margin_px, cfg.mini_margin_px)
    x, y, w, h = mini_window_rect((1920, 1080), (640, 480), cfg, "bottom-left")
    assert x == cfg.mini_margin_px and y + h + cfg.mini_bottom_px == 1080
    seen = [CORNERS[0]]
    for _ in CORNERS:
        seen.append(next_corner(seen[-1]))
    assert seen[-1] == CORNERS[0] and set(seen) == set(CORNERS)
    args = build_parser().parse_args(["--corner", "top-left"])
    assert config_from_args(args).mini_corner == "top-left"
    assert any("mini_corner" in e for e in Config(mini_corner="middle").validate())


def test_box_shift_moves_the_box_and_bad_shifts_are_rejected():
    c = config_from_args(build_parser().parse_args(["--box-shift", "0.1"]))
    assert abs(c.box_y_min - 0.35) < 1e-9 and abs(c.box_y_max - 0.90) < 1e-9
    bad = config_from_args(build_parser().parse_args(["--box-shift", "0.5"]))
    assert any("box_y_max" in e for e in bad.validate())


def test_pointer_defaults_to_the_fingertip_and_can_be_the_knuckle():
    from spark.gestures import INDEX_MCP, INDEX_TIP, POINTERS

    assert POINTERS[Config().pointer] == INDEX_TIP
    c = config_from_args(build_parser().parse_args(["--pointer", "knuckle"]))
    assert POINTERS[c.pointer] == INDEX_MCP
    assert any("pointer" in e for e in Config(pointer="thumb").validate())
