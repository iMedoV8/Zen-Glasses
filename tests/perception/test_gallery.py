import numpy as np
import pytest


def test_mine_name_only_if_sure_gallery_uses_best_example_and_cosine():
    from zen_glasses.perception.gallery import Gallery

    gallery = Gallery(2)
    assert gallery.best_match(np.array([1, 0])) == (None, 0)
    gallery.add(1, np.array([[0, 2], [3, 0]]))
    gallery.add(2, np.array([[10, 2]]))
    assert gallery.best_match(np.array([4, 0])) == (1, 1)
    assert gallery.best_match(np.array([4, 0]), {2}) == (2, pytest.approx(0.98058))
    gallery.remove(1)
    assert gallery.best_match(np.array([4, 0]))[0] == 2


@pytest.mark.parametrize("bad", [[[1, 0, 0]], [[np.nan, 1]], [[np.inf, 1]], [[0, 0]]])
def test_mine_name_only_if_sure_gallery_refuses_invalid_examples(bad):
    from zen_glasses.perception.gallery import Gallery

    gallery = Gallery(2)
    with pytest.raises(ValueError):
        gallery.add(1, np.array(bad))
    assert gallery.best_match(np.array([1, 0])) == (None, 0)


@pytest.mark.parametrize("bad", [[1, 0, 0], [np.nan, 1], [np.inf, 1], [0, 0]])
def test_mine_name_only_if_sure_gallery_refuses_invalid_queries(bad):
    from zen_glasses.perception.gallery import Gallery

    with pytest.raises(ValueError):
        Gallery(2).best_match(np.array(bad))


def test_mine_name_only_if_sure_gallery_does_not_name_equal_distinct_items():
    from zen_glasses.perception.gallery import Gallery

    gallery = Gallery(2)
    gallery.add(1, np.array([[1, 0], [2, 0]]))
    assert gallery.best_match(np.array([1, 0])) == (1, 1)
    gallery.add(2, np.array([[3, 0]]))
    assert gallery.best_match(np.array([1, 0])) == (None, 1)


def test_forget_delete_all_gallery_clears_fingerprints_and_can_learn_again():
    from zen_glasses.perception.gallery import Gallery

    gallery = Gallery(2)
    gallery.add(1, np.array([[1, 0], [2, 0]]))
    gallery.add(2, np.array([[0, 1]]))
    gallery.clear()
    assert gallery.best_match(np.array([1, 0])) == (None, 0)
    assert gallery.best_match(np.array([0, 1])) == (None, 0)
    gallery.add(3, np.array([[0, 1]]))
    assert gallery.best_match(np.array([0, 1])) == (3, 1)


def test_mine_name_only_if_sure_gallery_top_k_mean_rejects_single_outlier_view():
    from zen_glasses.perception.gallery import Gallery

    gallery = Gallery(2)
    gallery.add(1, np.array([[1.0, 0.0], [0.0, 1.0], [0.0, 1.0], [0.0, 1.0]]))
    consistent = [0.9, float(np.sqrt(1.0 - 0.9**2))]
    gallery.add(2, np.array([consistent, consistent, consistent]))

    query = np.array([1.0, 0.0])
    assert gallery.best_match(query) == (1, pytest.approx(1.0))
    assert gallery.best_match(query, top_k=1) == (1, pytest.approx(1.0))
    assert gallery.best_match(query, top_k=3) == (2, pytest.approx(0.9))
    assert gallery.best_match(query, {1}, top_k=3) == (1, pytest.approx(1 / 3))

    small = Gallery(2)
    small.add(1, np.array([[1.0, 0.0], [0.8, 0.6]]))
    small.add(2, np.array([[0.85, float(np.sqrt(1.0 - 0.85**2))]]))
    assert small.best_match(query, top_k=3) == (1, pytest.approx(0.9))

    tied = Gallery(2)
    tied.add(1, np.array([[0.8, 0.6]] * 3))
    tied.add(2, np.array([[0.8, -0.6]] * 3))
    assert tied.best_match(query, top_k=3) == (None, pytest.approx(0.8))

    for bad_k in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="top_k"):
            gallery.best_match(query, top_k=bad_k)
