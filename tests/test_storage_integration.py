"""Test de integración contra MySQL real.

Se SALTA automáticamente si no hay PyMySQL o no se puede conectar (p.ej. en CI
sin base de datos). Para ejecutarlo, levanta MySQL y exporta las MYSQL_* o usa:

    docker compose up -d mysql
    MYSQL_HOST=127.0.0.1 python -m pytest tests/test_storage_integration.py -q
"""
import datetime as dt
import uuid

import pytest

from pepe_profiler.collapsed import CollapsedProfile

pymysql = pytest.importorskip("pymysql")


@pytest.fixture()
def store():
    from pepe_profiler.storage import Storage

    s = Storage.from_env()
    try:
        s.connect()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"MySQL no disponible: {exc}")
    s.init_schema()
    yield s
    s.close()


def test_roundtrip_and_compare(store):
    service = f"test-{uuid.uuid4().hex[:8]}"
    before = CollapsedProfile.parse("main;slow 20\nmain;fast 80\n")
    after = CollapsedProfile.parse("main;slow 60\nmain;fast 40\n")

    bid = store.save(before, service=service,
                     captured_at=dt.datetime.now() - dt.timedelta(days=1))
    aid = store.save(after, service=service, captured_at=dt.datetime.now())

    # roundtrip exacto
    assert store.load(bid).stacks == before.stacks

    # listado
    ids = [r.id for r in store.list_profiles(service=service)]
    assert bid in ids and aid in ids

    # comparación
    diff = store.compare_ids(bid, aid)
    by_fn = {d.function: d for d in diff.functions}
    assert by_fn["slow"].delta_pct > 0
    assert by_fn["fast"].delta_pct < 0

    # tendencia
    trend = store.function_trend(service, "slow")
    assert len(trend) == 2
