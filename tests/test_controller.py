from __future__ import annotations

import dataclasses

from spark.actions import Actuator, DryRunActuator
from spark.config import Config
from spark.controller import Controller, State, map_to_screen
from spark.gestures import Gesture
from tests.conftest import FakeClock

G = Gesture
SCREEN = (1920, 1080)
CENTRE = (0.5, 0.375)  # centre of the active box


def make(clock: FakeClock, **overrides):
    overrides.setdefault("start_paused", False)
    cfg = dataclasses.replace(Config(), **overrides)
    act = DryRunActuator(SCREEN)
    return Controller(cfg, act, clock=clock), act


def feed(ctrl, clock, gesture, anchor=CENTRE, frames=1, dy=0.0, dx=0.0):
    """Feed ``frames`` frames, moving the anchor by (dx, dy) per frame."""
    x, y = anchor if anchor is not None else (0, 0)
    for _ in range(frames):
        clock.tick()
        if anchor is not None:
            x, y = x + dx, y + dy
        ctrl.update(gesture, (x, y) if anchor is not None else None)
    return (x, y)


def test_dry_run_satisfies_actuator_protocol():
    assert isinstance(DryRunActuator(), Actuator)


def test_map_to_screen_box_and_clamp():
    cfg = Config()
    assert map_to_screen((cfg.box_x_min, cfg.box_y_min), cfg, SCREEN) == (1, 1)
    x, y = map_to_screen((0.0, 0.0), cfg, SCREEN)  # outside the box: clamped
    assert (x, y) == (1, 1)
    x, y = map_to_screen((1.0, 1.0), cfg, SCREEN)
    assert (x, y) == (SCREEN[0] - 2, SCREEN[1] - 2)  # never the exact corner
    x, y = map_to_screen((0.5, (cfg.box_y_min + cfg.box_y_max) / 2), cfg, SCREEN)
    assert abs(x - 959.5) < 1e-6 and abs(y - 539.5) < 1e-6


def test_cursor_follows_hand(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.MOVE, anchor=(0.3, 0.3), frames=30)
    x0, _ = act.position
    feed(ctrl, clock, G.MOVE, anchor=(0.7, 0.3), frames=30)
    x1, _ = act.position
    assert x1 - x0 > 900  # 0.4 of a 0.7-wide box ~ 1097 px
    assert act.non_moves() == []


def test_move_only_when_position_changes(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.MOVE, frames=60)
    # A perfectly still hand produces one move, not sixty.
    assert len(act.named("move_to")) == 1


def test_other_gestures_do_not_move(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.FIST, frames=10, dx=0.01)
    assert act.calls == []


def pinch(ctrl, clock, seconds, anchor=CENTRE):
    feed(ctrl, clock, G.LEFT_PINCH, anchor=anchor, frames=round(seconds * 30))


def test_quick_pinch_is_exactly_one_click_on_release(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.MOVE, frames=5)
    pinch(ctrl, clock, 0.2)
    assert act.non_moves() == []  # nothing yet: the click comes on release
    feed(ctrl, clock, G.MOVE, frames=5)
    assert act.non_moves() == [("click", "left")]


def test_cursor_freezes_during_pinch(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.MOVE, frames=10)
    moves_before = len(act.named("move_to"))
    feed(ctrl, clock, G.LEFT_PINCH, frames=10, dx=0.01)
    assert len(act.named("move_to")) == moves_before
    assert ctrl.state is State.PINCHING


def test_long_pinch_drags(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.MOVE, frames=5)
    pinch(ctrl, clock, 0.5)
    assert ctrl.state is State.DRAGGING
    assert act.non_moves() == [("mouse_down",)]
    before = act.position
    feed(ctrl, clock, G.LEFT_PINCH, frames=15, dx=0.01)  # the cursor follows while dragging
    assert act.position != before
    feed(ctrl, clock, G.MOVE, frames=2)
    assert act.non_moves() == [("mouse_down",), ("mouse_up",)]
    assert ctrl.state is State.ACTIVE


def test_right_click_once_per_pinch_with_cooldown(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.RIGHT_PINCH, frames=30)  # held for 1 s: still one click
    assert act.named("click") == [("click", "right")]
    feed(ctrl, clock, G.MOVE, frames=3)
    feed(ctrl, clock, G.RIGHT_PINCH, frames=3)  # new pinch after cooldown: click 2
    assert len(act.named("click")) == 2
    feed(ctrl, clock, G.MOVE, frames=3)
    feed(ctrl, clock, G.RIGHT_PINCH, frames=3)  # 0.2 s after click 2: inside cooldown
    assert len(act.named("click")) == 2
    feed(ctrl, clock, G.MOVE, frames=20)
    feed(ctrl, clock, G.RIGHT_PINCH, frames=3)
    assert len(act.named("click")) == 3


def test_scroll_up_and_down(clock):
    ctrl, act = make(clock)
    step = ctrl.config.scroll_step
    end = feed(ctrl, clock, G.SCROLL, anchor=(0.5, 0.5), frames=10, dy=-step / 2)  # hand up
    ups = sum(n for _, n in act.named("scroll"))
    assert ups == 4  # first frame sets the reference; 9 half-steps = 4 whole notches
    feed(ctrl, clock, G.SCROLL, anchor=end, frames=20, dy=step / 2)  # hand down
    total = sum(n for _, n in act.named("scroll"))
    assert total < 0 and all(isinstance(n, int) for _, n in act.named("scroll"))


def test_volume_up_and_down(clock):
    ctrl, act = make(clock)
    step = ctrl.config.volume_step
    end = feed(ctrl, clock, G.VOLUME, anchor=(0.5, 0.5), frames=7, dy=-step / 2)
    assert act.named("volume") == [("volume", "up")] * 3
    feed(ctrl, clock, G.VOLUME, anchor=end, frames=5, dy=step / 2)
    assert act.named("volume")[3:] == [("volume", "down")] * 2


def test_scroll_reference_resets_between_gestures(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.SCROLL, anchor=(0.5, 0.5), frames=2)
    feed(ctrl, clock, G.FIST, anchor=(0.5, 0.2), frames=2)  # move hand while resting
    feed(ctrl, clock, G.SCROLL, anchor=(0.5, 0.2), frames=2)
    assert act.named("scroll") == []


def test_lock_blocks_everything(clock):
    ctrl, act = make(clock)
    ctrl.lock()
    for g in (G.MOVE, G.LEFT_PINCH, G.MOVE, G.RIGHT_PINCH, G.SCROLL, G.VOLUME):
        feed(ctrl, clock, g, frames=20, dy=-0.01)
    assert act.calls == []


def test_hand_lost_mid_drag_releases_without_click(clock):
    ctrl, act = make(clock)
    pinch(ctrl, clock, 0.5)
    assert ctrl.state is State.DRAGGING
    feed(ctrl, clock, None, anchor=None, frames=10)
    assert act.non_moves() == [("mouse_down",), ("mouse_up",)]
    assert ctrl.state is State.ACTIVE


def test_hand_lost_mid_pinch_does_nothing(clock):
    ctrl, act = make(clock)
    pinch(ctrl, clock, 0.2)
    feed(ctrl, clock, None, anchor=None, frames=10)
    feed(ctrl, clock, G.MOVE, frames=5)  # hand returns: still no click
    assert act.non_moves() == []


def test_brief_dropout_keeps_drag(clock):
    ctrl, act = make(clock)
    pinch(ctrl, clock, 0.5)
    feed(ctrl, clock, None, anchor=None, frames=2)  # 67 ms < 150 ms grace
    assert ctrl.state is State.DRAGGING
    feed(ctrl, clock, G.LEFT_PINCH, frames=5)
    assert act.non_moves() == [("mouse_down",)]


def test_lock_mid_drag_releases_button(clock):
    ctrl, act = make(clock)
    pinch(ctrl, clock, 0.5)
    ctrl.lock("key")
    assert ctrl.state is State.LOCKED
    assert act.non_moves() == [("mouse_down",), ("mouse_up",)]


def test_shutdown_mid_drag_releases_button_once(clock):
    ctrl, act = make(clock)
    pinch(ctrl, clock, 0.5)
    ctrl.shutdown()
    ctrl.shutdown()
    assert act.non_moves() == [("mouse_down",), ("mouse_up",)]


def test_palm_hold_toggles_lock(clock):
    ctrl, act = make(clock)
    feed(ctrl, clock, G.OPEN_PALM, frames=20)
    assert ctrl.state is State.ACTIVE and 0 < ctrl.palm_progress < 1
    feed(ctrl, clock, G.OPEN_PALM, frames=15)
    assert ctrl.state is State.LOCKED
    feed(ctrl, clock, G.OPEN_PALM, frames=60)  # keep holding: no second toggle
    assert ctrl.state is State.LOCKED
    feed(ctrl, clock, G.FIST, frames=2)
    feed(ctrl, clock, G.OPEN_PALM, frames=32)
    assert ctrl.state is State.ACTIVE


def test_full_pipeline_synthetic_hand_click_and_drag(clock):
    """Landmarks -> recognizer (hysteresis + debounce) -> controller -> actuator."""
    from spark.gestures import ANCHOR, GestureRecognizer
    from tests.conftest import make_hand

    ctrl, act = make(clock)
    rec = GestureRecognizer(ctrl.config)
    point = make_hand(index=True, middle=False, ring=False, pinky=False)
    pinched = make_hand(index=True, middle=False, ring=False, pinky=False, pinch="index")

    def run(lm, frames):
        for _ in range(frames):
            clock.tick()
            ctrl.update(rec.update(lm), lm[ANCHOR])

    run(point, 10)
    run(pinched, 6)  # ~0.1 s of stable pinch
    run(point, 6)
    assert act.non_moves() == [("click", "left")]
    run(pinched, 25)  # ~0.75 s: becomes a drag
    run(point, 6)
    assert act.non_moves()[1:] == [("mouse_down",), ("mouse_up",)]


# ------------------------------------------------------- box shaped like screen
def _ratio(cfg, frame):
    fw, fh = frame
    return ((cfg.box_x_max - cfg.box_x_min) * fw) / ((cfg.box_y_max - cfg.box_y_min) * fh)


def test_box_takes_the_screen_shape_and_stays_in_the_picture():
    from spark.config import Config
    from spark.controller import fit_box_to_screen

    for frame in ((640, 480), (480, 270), (1280, 720)):
        for screen in ((1920, 1080), (1440, 900), (1280, 1024)):
            cfg = fit_box_to_screen(Config(), frame, screen)
            assert abs(_ratio(cfg, frame) - screen[0] / screen[1]) < 1e-6
            assert 0 <= cfg.box_x_min < cfg.box_x_max <= 1
            assert 0 <= cfg.box_y_min < cfg.box_y_max <= 1
            assert cfg.validate() == []


def test_box_shape_can_be_turned_off():
    from spark.config import Config
    from spark.controller import fit_box_to_screen

    cfg = Config(box_match_screen=False)
    assert fit_box_to_screen(cfg, (640, 480), (1920, 1080)) is cfg


# ------------------------------------------------------------ pointer hold
def _hold_setup():
    from spark.actions import DryRunActuator
    from spark.config import Config
    from spark.controller import Controller
    from tests.conftest import FakeClock

    clock = FakeClock()
    act = DryRunActuator()
    ctrl = Controller(Config(start_paused=False), act, clock=clock)
    return ctrl, act, clock


def _moves(act):
    return [e for e in act.calls if e[0] == "move_to"]


def test_pointer_holds_after_resting_one_second_and_ignores_trembling():
    from spark.gestures import Gesture

    ctrl, act, clock = _hold_setup()
    for _ in range(40):  # 1.33 s resting at the same spot
        ctrl.update(Gesture.MOVE, (0.5, 0.5))
        clock.tick()
    assert ctrl.pointer_held
    before = len(_moves(act))
    for i in range(30):  # small trembling, inside the release distance
        ctrl.update(Gesture.MOVE, (0.5 + 0.01 * (i % 2), 0.5))
        clock.tick()
    assert ctrl.pointer_held and len(_moves(act)) == before


def test_a_clear_move_lets_go_and_glides_without_a_jump():
    from spark.gestures import Gesture

    ctrl, act, clock = _hold_setup()
    for _ in range(40):
        ctrl.update(Gesture.MOVE, (0.5, 0.5))
        clock.tick()
    held_x = _moves(act)[-1][1]
    ctrl.update(Gesture.MOVE, (0.56, 0.5))  # a clear move
    clock.tick()
    assert not ctrl.pointer_held
    first_x = _moves(act)[-1][1]
    assert abs(first_x - held_x) < 40  # continues from the held spot
    for _ in range(30):
        ctrl.update(Gesture.MOVE, (0.56, 0.5))
        clock.tick()
    assert _moves(act)[-1][1] > held_x + 100  # then reaches the finger


def test_moving_hand_never_holds_and_hold_can_be_disabled():
    import dataclasses

    from spark.gestures import Gesture

    ctrl, act, clock = _hold_setup()
    for i in range(60):
        ctrl.update(Gesture.MOVE, (0.3 + i * 0.005, 0.5))
        clock.tick()
    assert not ctrl.pointer_held
    ctrl.config = dataclasses.replace(ctrl.config, hold_after_s=0)
    for _ in range(60):
        ctrl.update(Gesture.MOVE, (0.5, 0.5))
        clock.tick()
    assert not ctrl.pointer_held


def _aim_then_fold(ctrl, clock, final):
    """Point still at a target, then fold the finger (tip slides down) into ``final``."""
    feed(ctrl, clock, G.MOVE, anchor=(0.5, 0.5), frames=20)
    aimed = ctrl._last_pos
    feed(ctrl, clock, G.MOVE, anchor=(0.5, 0.5), frames=4, dy=0.02)  # folding, still "pointing"
    assert ctrl._last_pos[1] > aimed[1] + 50  # the cursor has slid down
    feed(ctrl, clock, final, anchor=(0.5, 0.6), frames=3)
    return aimed


def test_fist_double_click_lands_where_you_aimed(clock):
    ctrl, act = make(clock, bindings={**Config().bindings, "FIST": "double_click"}, hold_after_s=0.0)
    aimed = _aim_then_fold(ctrl, clock, G.FIST)
    assert act.non_moves() == [("click", "left"), ("click", "left")]
    assert act.position == aimed


def test_pinch_click_lands_where_you_aimed(clock):
    ctrl, act = make(clock, hold_after_s=0.0)
    aimed = _aim_then_fold(ctrl, clock, G.LEFT_PINCH)
    feed(ctrl, clock, G.MOVE, anchor=(0.5, 0.6), frames=1)  # release: click
    assert ("click", "left") in act.non_moves()
    click_at = [c for c in act.calls if c[0] in ("move_to", "click")]
    last_move_before_click = [c for c in click_at[:click_at.index(("click", "left"))] if c[0] == "move_to"][-1]
    assert last_move_before_click[1:] == aimed


def test_rewind_can_be_turned_off(clock):
    ctrl, act = make(clock, bindings={**Config().bindings, "FIST": "double_click"},
                     hold_after_s=0.0, click_rewind_s=0.0)
    aimed = _aim_then_fold(ctrl, clock, G.FIST)
    assert act.position != aimed


def test_no_rewind_when_the_pose_did_not_come_from_pointing(clock):
    ctrl, act = make(clock, bindings={**Config().bindings, "FIST": "double_click"}, hold_after_s=0.0)
    feed(ctrl, clock, G.MOVE, anchor=(0.5, 0.5), frames=20)
    feed(ctrl, clock, G.SCROLL, anchor=(0.5, 0.5), frames=5)
    before = len([c for c in act.calls if c[0] == "move_to"])
    feed(ctrl, clock, G.FIST, anchor=(0.5, 0.5), frames=3)
    assert len([c for c in act.calls if c[0] == "move_to"]) == before
