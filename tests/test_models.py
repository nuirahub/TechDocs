import pytest

from techdocs.models import BBox


def test_iou_identical_and_disjoint():
    box = BBox(x0=0, y0=0, x1=10, y1=10)
    assert box.iou(box) == 1.0
    assert box.iou(BBox(x0=20, y0=20, x1=30, y1=30)) == 0.0


def test_iou_partial_overlap():
    a = BBox(x0=0, y0=0, x1=10, y1=10)
    b = BBox(x0=5, y0=0, x1=15, y1=10)
    assert a.iou(b) == pytest.approx(50 / 150)


def test_enclosing():
    boxes = [BBox(x0=1, y0=2, x1=3, y1=4), BBox(x0=0, y0=5, x1=6, y1=7)]
    assert BBox.enclosing(boxes).as_list() == [0, 2, 6, 7]


def test_enclosing_requires_boxes():
    with pytest.raises(ValueError):
        BBox.enclosing([])
