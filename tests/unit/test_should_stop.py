from zen_glasses.train import runner


def test_stops_after_three_epochs_without_improvement():
    assert runner.should_stop([0.1, 0.2, 0.2, 0.2, 0.2], 3)


def test_keeps_training_after_an_improvement():
    assert not runner.should_stop([0.1, 0.2, 0.19, 0.21], 3)


def test_keeps_training_until_patience_is_reached():
    assert not runner.should_stop([0.2, 0.1], 2)


def test_keeps_training_when_patience_is_disabled():
    assert not runner.should_stop([0.1, 0.2, 0.2, 0.2, 0.2], None)
