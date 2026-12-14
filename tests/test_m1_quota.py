
from unittest.mock import MagicMock

import pytest

from ingestion.loader import check_and_increment_quota


def test_quota_allowed():

    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = (1,)

    result = check_and_increment_quota(
        conn, "alpaca", 1000
    )

    assert result is True
    conn.execute.assert_called_once()


def test_quota_exhausted():

    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = None

    result = check_and_increment_quota(
        conn, "alpaca", 1000
    )

    assert result is False


def test_planned_calls_exceed_cap():

    conn = MagicMock()

    result = check_and_increment_quota(
        conn, "alpaca", 10, 11
    )

    assert result is False
    conn.execute.assert_not_called()


def test_invalid_daily_cap():

    conn = MagicMock()

    with pytest.raises(ValueError):
        check_and_increment_quota(
            conn, "alpaca", -1
        )

    conn.execute.assert_not_called()


def test_invalid_planned_calls():

    conn = MagicMock()

    with pytest.raises(ValueError):
        check_and_increment_quota(
            conn, "alpaca", 1000, 0
        )

    conn.execute.assert_not_called()


def test_quota_parameters():

    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = (5,)

    result = check_and_increment_quota(
        conn, "tiingo", 450, 5
    )

    params = conn.execute.call_args.args[1]

    assert result is True
    assert params["provider"] == "tiingo"
    assert params["daily_cap"] == 450
    assert params["planned_calls"] == 5
