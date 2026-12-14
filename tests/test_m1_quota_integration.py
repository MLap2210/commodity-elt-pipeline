
import os
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from dotenv import dotenv_values

from ingestion.loader import check_and_increment_quota


# Only run when explicitly enabled
pytestmark = pytest.mark.skipif(
    os.getenv("RUN_M1_DB_TESTS") != "1",
    reason="Local database integration test",
)


env = dotenv_values(".env", encoding="utf-8-sig")


def connect_db():
    return psycopg.connect(
        host="127.0.0.1",
        port=5433,
        dbname=env.get("POSTGRES_DB") or "commodity_elt",
        user=env.get("POSTGRES_USER") or "commodity",
        password=env.get("POSTGRES_PASSWORD") or "",
        autocommit=True,
        connect_timeout=5,
        options="-c timezone=UTC -c statement_timeout=8000",
    )


@pytest.fixture
def provider():

    name = "m1_test_" + uuid4().hex[:16]

    try:
        yield name

    finally:
        with connect_db() as conn:

            conn.execute(
                """
                DELETE FROM ops.api_quota_log
                WHERE provider = %s
                """,
                (name,),
            )


def get_call_count(conn, provider):

    row = conn.execute(
        """
        SELECT call_count
        FROM ops.api_quota_log
        WHERE provider = %s
          AND usage_date = CURRENT_DATE
        """,
        (provider,),
    ).fetchone()

    return row[0] if row else 0


# TEST 1: Quota limit and database persistence
def test_quota_real_database(provider):

    daily_cap = 3

    with connect_db() as conn:

        assert get_call_count(conn, provider) == 0

        # First request
        assert check_and_increment_quota(
            conn, provider, daily_cap
        ) is True

        assert get_call_count(conn, provider) == 1

        # Reserve another two requests
        assert check_and_increment_quota(
            conn, provider, daily_cap, planned_calls=2
        ) is True

        assert get_call_count(conn, provider) == 3

        # Quota exhausted
        assert check_and_increment_quota(
            conn, provider, daily_cap
        ) is False

        assert get_call_count(conn, provider) == 3

    # Verify committed data using another connection
    with connect_db() as conn:
        assert get_call_count(conn, provider) == 3


# TEST 2: Concurrent requests
def test_quota_concurrency(provider):

    daily_cap = 5
    total_requests = 20

    def reserve_quota(_):

        with connect_db() as conn:

            return check_and_increment_quota(
                conn,
                provider,
                daily_cap,
            )

    with ThreadPoolExecutor(max_workers=8) as executor:

        results = list(
            executor.map(
                reserve_quota,
                range(total_requests),
            )
        )

    allowed = sum(results)
    blocked = total_requests - allowed

    print(f"Allowed: {allowed}")
    print(f"Blocked: {blocked}")

    assert allowed == 5
    assert blocked == 15

    with connect_db() as conn:

        assert get_call_count(conn, provider) == 5
