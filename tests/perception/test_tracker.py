import pytest

BOX = (0, 0, 10, 10)


def test_mine_find_objects_tracks_use_best_overlap_one_to_one():
    from zen_glasses.perception.tracker import Tracker, iou

    assert iou(BOX, (5, 0, 15, 10)) == pytest.approx(1 / 3)
    assert iou(BOX, (10, 0, 20, 10)) == 0
    assert iou((0, 0, 0, 0), (0, 0, 0, 0)) == 0
    tracker = Tracker()
    first = tracker.update([BOX, (5, 0, 15, 10)], [None, None])
    second = tracker.update([(4, 0, 14, 10), BOX, BOX], [None] * 3)
    assert [track for track, _ in second[:2]] == [first[1][0], first[0][0]]
    assert len({track for track, _ in second}) == 3


def test_mine_name_only_if_sure_track_gap_breaks_run_without_losing_id():
    from zen_glasses.perception.tracker import Tracker

    tracker = Tracker()
    track, name = tracker.update([BOX], [7])[0]
    assert name is None
    assert tracker.update([BOX], [7]) == [(track, None)]
    tracker.update([], [])
    assert tracker.update([BOX], [7]) == [(track, None)]
    assert tracker.update([BOX], [7]) == [(track, None)]
    assert tracker.update([BOX], [7]) == [(track, 7)]
    assert tracker.update([BOX], [8]) == [(track, None)]
    for _ in range(10):
        tracker.update([], [])
    new_track, name = tracker.update([BOX], [7])[0]
    assert new_track > track and name is None
    tracker.reset()
    assert tracker.update([BOX], [7])[0][0] > new_track


def test_mine_find_objects_tracks_refuse_overlap_below_point_three():
    from zen_glasses.perception.tracker import Tracker

    tracker = Tracker()
    first, _ = tracker.update([BOX], [None])[0]
    second, _ = tracker.update([(6, 0, 16, 10)], [None])[0]
    assert second != first


def test_remind_fire_tracker_starts_each_matching_run_at_its_first_picture():
    from zen_glasses.perception.tracker import Tracker

    tracker = Tracker()
    track, _ = tracker.update([BOX], [7], arrived_at=0)[0]
    assert tracker.confirmed_since(track) is None
    tracker.update([BOX], [7], arrived_at=1)
    assert tracker.confirmed_since(track) is None
    tracker.update([BOX], [7], arrived_at=2)
    assert tracker.confirmed_since(track) == 0
    for boxes, candidates in (([BOX], [8]), ([BOX], [None]), ([], [])):
        tracker.update(boxes, candidates, arrived_at=3)
        assert tracker.confirmed_since(track) is None
        for time in (4, 5, 6):
            tracker.update([BOX], [7], arrived_at=time)
        assert tracker.confirmed_since(track) == 4
    tracker.clear_names()
    assert tracker.confirmed_since(track) is None
    tracker.reset()
    assert tracker.confirmed_since(track) is None


def test_forget_delete_all_tracker_clears_every_matching_name_and_keeps_other_runs():
    from zen_glasses.perception.tracker import Tracker

    tracker = Tracker()
    boxes = [BOX, (10, 0, 20, 10), (20, 0, 30, 10)]
    for time in (1, 2, 3):
        result = tracker.update(boxes, [7, 7, 8], arrived_at=time)
    first, second, other = [track for track, _ in result]
    assert [tracker.confirmed_since(track) for track in (first, second, other)] == [1, 1, 1]

    tracker.forget(7)
    assert [tracker.confirmed_since(track) for track in (first, second, other)] == [None, None, 1]
    assert tracker.update(boxes, [7, 7, 8], arrived_at=4) == [(first, None), (second, None), (other, 8)]
    tracker.forget(None)
    assert tracker.confirmed_since(other) is None
    assert tracker.update([boxes[2]], [8], arrived_at=5)[0][0] > other


def test_faces_name_if_sure_trackers_share_ids_across_resets_and_forget():
    from itertools import count

    from zen_glasses.perception.tracker import Tracker

    ids = count(1)
    items, faces = Tracker(ids), Tracker(ids)
    assert items.update([BOX], [1]) == [(1, None)]
    assert faces.update([BOX], [2]) == [(2, None)]
    assert items.update([BOX, (20, 0, 30, 10)], [1, 3]) == [(1, None), (3, None)]
    items.reset()
    faces.forget(None)
    assert faces.update([BOX], [2]) == [(4, None)]
    assert items.update([BOX], [1]) == [(5, None)]
