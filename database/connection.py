
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

from config import DATABASE_URL


@contextmanager
def get_connection() -> Iterator[psycopg.Connection]:
    """
    Membuka koneksi PostgreSQL menggunakan Psycopg 3.

    Koneksi akan:
    - Commit jika operasi berhasil.
    - Rollback jika terjadi error.
    - Ditutup setelah selesai digunakan.
    """

    with psycopg.connect(
        conninfo=DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=5
    ) as connection:

        yield connection


def test_connection():
    """
    Menguji koneksi ke PostgreSQL.
    """

    with get_connection() as connection:

        result = connection.execute(
            """
            SELECT
                current_database() AS database_name,
                current_user AS database_user,
                NOW() AS server_time
            """
        )

        return result.fetchone()
