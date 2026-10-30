"""Tests for huntloop.verify."""

from __future__ import annotations

import pytest

from huntloop.verify import normalize_rows, normalize_value, result_hash, verify


def test_normalize_value() -> None:
    assert normalize_value(None) is None
    assert normalize_value(True) == 1
    assert normalize_value(3.0) == 3
    assert isinstance(normalize_value(3.0), int)
    assert normalize_value(0.1234567891) == 0.123457
    assert normalize_value("  hi ") == "hi"
    assert normalize_value(b"\x01\xff") == "01ff"
    assert normalize_value(7) == 7


def test_normalize_value_rejects_unknown_type() -> None:
    with pytest.raises(TypeError):
        normalize_value(object())


def test_normalize_rows() -> None:
    assert normalize_rows([(1.0, " a ")]) == [(1, "a")]


def test_order_insensitive_pass() -> None:
    result = verify([(2,), (1,)], [(1,), (2,)], ordered=False)
    assert result.passed
    assert result.f1 == 1.0


def test_ordered_fails_on_reordering() -> None:
    assert not verify([(2,), (1,)], [(1,), (2,)], ordered=True).passed
    assert verify([(1,), (2,)], [(1,), (2,)], ordered=True).passed


def test_duplicates_are_counted() -> None:
    result = verify([(1,), (1,)], [(1,), (2,)], ordered=False)
    assert not result.passed
    assert result.precision == 0.5
    assert result.recall == 0.5
    assert not verify([(1,), (1,)], [(1,)], ordered=False).passed


def test_float_and_type_tolerance() -> None:
    assert verify([(1.0, "a ")], [(1, "a")], ordered=False).passed
    assert verify([(0.1 + 0.2,)], [(0.3,)], ordered=False).passed
    assert verify([(True,)], [(1,)], ordered=False).passed


def test_partial_credit_math() -> None:
    result = verify([(1,), (2,), (3,)], [(1,), (2,), (4,), (5,)], ordered=False)
    assert not result.passed
    assert result.precision == pytest.approx(2 / 3)
    assert result.recall == pytest.approx(2 / 4)
    assert result.f1 == pytest.approx(2 * (2 / 3) * 0.5 / (2 / 3 + 0.5))


def test_column_count_mismatch_scores_zero() -> None:
    result = verify([(1, 2)], [(1,)], ordered=False)
    assert (result.passed, result.precision, result.recall, result.f1) == (False, 0, 0, 0)


def test_empty_cases() -> None:
    both = verify([], [], ordered=False)
    assert both.passed
    assert both.f1 == 1.0
    empty_submission = verify([], [(1,)], ordered=False)
    assert not empty_submission.passed
    assert (empty_submission.precision, empty_submission.recall, empty_submission.f1) == (0, 0, 0)
    extra = verify([(1,)], [], ordered=False)
    assert not extra.passed
    assert extra.f1 == 0.0


def test_no_overlap_gives_zero_f1() -> None:
    assert verify([(1,)], [(2,)], ordered=False).f1 == 0.0


def test_hash_ignores_order_when_unordered() -> None:
    assert result_hash([(1, "a"), (2, None)], ordered=False) == result_hash(
        [(2, None), (1, "a")], ordered=False
    )


def test_hash_is_order_sensitive_when_ordered() -> None:
    assert result_hash([(1,), (2,)], ordered=True) != result_hash([(2,), (1,)], ordered=True)


def test_hash_uses_normalized_values() -> None:
    assert result_hash([(1.0,)], ordered=True) == result_hash([(1,)], ordered=True)
    assert len(result_hash([], ordered=True)) == 64
