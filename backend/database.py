import logging
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg import Connection, IsolationLevel
from psycopg.rows import DictRow, dict_row

import config
from errors import DataUnavailable

logger = logging.getLogger(__name__)


@contextmanager
def read_transaction() -> Iterator[Connection[DictRow]]:
    try:
        with psycopg.connect(
            host=config.PGHOST,
            port=config.PGPORT,
            dbname=config.PGDATABASE,
            user=config.PGUSER,
            password=config.PGPASSWORD,
            connect_timeout=5,
            row_factory=dict_row,
        ) as connection:
            connection.read_only = True
            connection.isolation_level = IsolationLevel.REPEATABLE_READ
            connection.execute("SET LOCAL TIME ZONE 'UTC'")
            connection.execute("SET LOCAL statement_timeout = '10s'")
            yield connection
    except psycopg.Error as error:
        logger.warning("Mart read failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise DataUnavailable() from error
