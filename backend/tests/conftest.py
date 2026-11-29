import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("DATABASE_URL", "postgresql://wangxu:wangxu-local-only@localhost:17929/wangxu")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("PROJECT_ID", "wangxu-0010")
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret")


def use_fresh_test_database():
    """Point DATABASE_URL at a freshly created <dbname>_test so integration tests
    never touch development or demo data. Skipped silently when no server answers."""
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    parts = conninfo_to_dict(os.environ["DATABASE_URL"])
    test_db = f"{parts['dbname']}_test"
    try:
        with psycopg.connect(make_conninfo(**{**parts, "dbname": "postgres"}),
                             connect_timeout=2, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(test_db)))
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_db)))
    except Exception:
        return
    os.environ["DATABASE_URL"] = make_conninfo(**{**parts, "dbname": test_db})


use_fresh_test_database()
