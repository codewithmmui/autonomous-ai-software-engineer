import pytest

from sample_app import paginate


def test_first_page_has_requested_size() -> None:
    assert paginate([1, 2, 3, 4, 5, 6], page=1, page_size=3) == [1, 2, 3]


def test_second_page_starts_after_first_page() -> None:
    assert paginate([1, 2, 3, 4, 5, 6], page=2, page_size=3) == [4, 5, 6]


def test_page_numbers_are_one_based() -> None:
    with pytest.raises(ValueError, match="page must be at least 1"):
        paginate([1, 2, 3], page=0, page_size=2)
