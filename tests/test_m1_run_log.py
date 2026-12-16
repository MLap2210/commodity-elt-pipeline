
import os
from uuid import uuid4

import psycopg
import pytest
from dotenv import dotenv_values

from ingestion.run_log import (
    start_pipeline_run,
    finish_pipeline_run,
    track_pipeline_run,
)


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_M1_DB_TESTS") != "1",
    reason="Local database integration test",
)


env = dotenv_values(
    ".env",
    encoding="utf-8-sig",
)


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
def dag_id():

    name = "m1_test_" + uuid4().hex

    try:
        yield name

    finally:

        with connect_db() as conn:

            conn.execute(
                """
                DELETE FROM ops.pipeline_runs
                WHERE dag_id = %s
                """,
                (name,),
            )


def get_run(run_id):

    with connect_db() as conn:

        return conn.execute(
            """
            SELECT
                status,
                rows_loaded,
                started_at,
                finished_at,
                notes
            FROM ops.pipeline_runs
            WHERE run_id = %s
            """,
            (run_id,),
        ).fetchone()


# TEST 1: Start pipeline
def test_start_pipeline(dag_id):

    with connect_db() as conn:

        run_id = start_pipeline_run(
            conn,
            dag_id,
        )

    row = get_run(run_id)

    assert row[0] == "running"
    assert row[1] == 0
    assert row[2] is not None
    assert row[3] is None

    print("\nPipeline started: PASS")


# TEST 2: Finish pipeline
def test_finish_pipeline(dag_id):

    with connect_db() as conn:

        run_id = start_pipeline_run(
            conn,
            dag_id,
        )

        finish_pipeline_run(
            conn,
            run_id=run_id,
            status="success",
            rows_loaded=100,
            notes="Test success",
        )

    row = get_run(run_id)

    assert row[0] == "success"
    assert row[1] == 100
    assert row[3] is not None
    assert row[3] >= row[2]
    assert row[4] == "Test success"

    print("\nPipeline finished: PASS")


# TEST 3: Automatic success
def test_automatic_success(dag_id):

    with connect_db() as conn:

        with track_pipeline_run(
            conn,
            dag_id,
        ) as run:

            run.rows_loaded += 30
            run.rows_loaded += 20

            run_id = run.run_id

    row = get_run(run_id)

    assert row[0] == "success"
    assert row[1] == 50
    assert row[3] is not None

    print("\nAutomatic success: PASS")


# TEST 4: Automatic failure
def test_automatic_failure(dag_id):

    with connect_db() as conn:

        with pytest.raises(
            RuntimeError,
            match="Simulated API failure",
        ):

            with track_pipeline_run(
                conn,
                dag_id,
            ) as run:

                run_id = run.run_id

                raise RuntimeError(
                    "Simulated API failure"
                )

    row = get_run(run_id)

    assert row[0] == "failed"
    assert row[1] == 0
    assert row[3] is not None
    assert row[4] == "RuntimeError"

    print("\nAutomatic failure: PASS")


# TEST 5: Invalid status
def test_invalid_status(dag_id):

    with connect_db() as conn:

        run_id = start_pipeline_run(
            conn,
            dag_id,
        )

        with pytest.raises(ValueError):

            finish_pipeline_run(
                conn,
                run_id=run_id,
                status="unknown",
            )

    row = get_run(run_id)

    assert row[0] == "running"


# TEST 6: Prevent double finalization
def test_double_finish(dag_id):

    with connect_db() as conn:

        run_id = start_pipeline_run(
            conn,
            dag_id,
        )

        finish_pipeline_run(
            conn,
            run_id,
            "success",
            rows_loaded=10,
        )

        with pytest.raises(ValueError):

            finish_pipeline_run(
                conn,
                run_id,
                "failed",
            )

    row = get_run(run_id)

    assert row[0] == "success"
    assert row[1] == 10
