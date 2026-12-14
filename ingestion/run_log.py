
"""Pipeline run tracking for Member 1."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any


logger = logging.getLogger(__name__)


@dataclass
class PipelineRun:

    run_id: int
    rows_loaded: int = 0


def start_pipeline_run(
    conn: Any,
    dag_id: str,
) -> int:

    if not dag_id or len(dag_id) > 64:
        raise ValueError("Invalid dag_id")

    sql = """
    INSERT INTO ops.pipeline_runs (
        dag_id,
        status,
        rows_loaded
    )
    VALUES (%s, 'running', 0)
    RETURNING run_id;
    """

    with conn.transaction():

        row = conn.execute(
            sql,
            (dag_id,),
        ).fetchone()

    return row[0]


def finish_pipeline_run(
    conn: Any,
    run_id: int,
    status: str,
    rows_loaded: int = 0,
    notes: str | None = None,
) -> None:

    if status not in ("success", "failed"):
        raise ValueError("Invalid final status")

    if rows_loaded < 0:
        raise ValueError("Invalid rows_loaded")

    sql = """
    UPDATE ops.pipeline_runs
    SET
        finished_at = NOW(),
        status = %s,
        rows_loaded = %s,
        notes = %s
    WHERE run_id = %s
      AND status = 'running'
    RETURNING run_id;
    """

    with conn.transaction():

        row = conn.execute(
            sql,
            (
                status,
                rows_loaded,
                notes,
                run_id,
            ),
        ).fetchone()

        if row is None:
            raise ValueError(
                "Pipeline run not found or already finished"
            )


@contextmanager
def track_pipeline_run(
    conn: Any,
    dag_id: str,
):

    run_id = start_pipeline_run(
        conn,
        dag_id,
    )

    run = PipelineRun(run_id=run_id)

    logger.info(
        "Pipeline started: run_id=%s",
        run_id,
    )

    try:

        yield run

    except Exception as error:

        try:

            finish_pipeline_run(
                conn,
                run_id=run_id,
                status="failed",
                rows_loaded=run.rows_loaded,
                notes=type(error).__name__,
            )

        except Exception as log_error:

            logger.error(
                "Failed to finalize run %s: %s",
                run_id,
                type(log_error).__name__,
            )

        logger.error(
            "Pipeline failed: run_id=%s",
            run_id,
        )

        # Propagate error to Airflow
        raise

    else:

        finish_pipeline_run(
            conn,
            run_id=run_id,
            status="success",
            rows_loaded=run.rows_loaded,
            notes="Ingestion completed",
        )

        logger.info(
            "Pipeline completed: run_id=%s, rows=%s",
            run_id,
            run.rows_loaded,
        )
