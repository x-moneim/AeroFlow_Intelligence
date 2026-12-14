import logging
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager

import psycopg
from psycopg import Connection, IsolationLevel
from psycopg.rows import DictRow, dict_row

import config
from errors import DataUnavailable

logger = logging.getLogger(__name__)


@contextmanager
def _transaction(*, read_only: bool) -> Iterator[Connection[DictRow]]:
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
            if read_only:
                connection.read_only = True
                connection.isolation_level = IsolationLevel.REPEATABLE_READ
            connection.execute("SET LOCAL TIME ZONE 'UTC'")
            connection.execute("SET LOCAL statement_timeout = '10s'")
            yield connection
    except psycopg.Error as error:
        logger.warning("Database transaction failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise DataUnavailable() from error


def read_transaction() -> AbstractContextManager[Connection[DictRow]]:
    return _transaction(read_only=True)


def write_transaction() -> AbstractContextManager[Connection[DictRow]]:
    return _transaction(read_only=False)
