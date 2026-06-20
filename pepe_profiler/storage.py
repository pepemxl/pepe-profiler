"""Persistencia de perfiles en MySQL para comparar capturas entre días.

Guarda cada captura como su texto *collapsed* + metadata, y además des-normaliza
los samples por función en `function_samples` para consultas de tendencia rápidas
sin re-parsear.

Requiere PyMySQL (`pip install '.[mysql]'`). El import es diferido para que el
resto del paquete funcione sin la dependencia.
"""
from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .collapsed import CollapsedProfile
from .diff import ProfileDiff, compare

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS profiles (
        id            BIGINT AUTO_INCREMENT PRIMARY KEY,
        service       VARCHAR(255) NOT NULL,
        lang          VARCHAR(32)  NOT NULL DEFAULT 'mixed',
        captured_at   DATETIME     NOT NULL,
        capture_date  DATE         NOT NULL,
        duration_s    INT,
        frequency_hz  INT,
        total_samples BIGINT       NOT NULL,
        label         VARCHAR(255),
        collapsed     MEDIUMTEXT   NOT NULL,
        created_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_service_date (service, capture_date)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS function_samples (
        profile_id    BIGINT       NOT NULL,
        `function`    VARCHAR(512) NOT NULL,
        self_samples  BIGINT       NOT NULL,
        total_samples BIGINT       NOT NULL,
        PRIMARY KEY (profile_id, `function`(191)),
        INDEX idx_function (`function`(191)),
        FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
]


@dataclass
class ProfileRow:
    id: int
    service: str
    lang: str
    captured_at: _dt.datetime
    capture_date: _dt.date
    total_samples: int
    label: Optional[str]


class Storage:
    def __init__(
        self,
        host: str = "localhost",
        port: int = 3306,
        user: str = "profiler",
        password: str = "profiler",
        database: str = "profiler",
    ) -> None:
        self.params = dict(
            host=host, port=int(port), user=user, password=password, database=database
        )
        self._conn = None

    @classmethod
    def from_env(cls) -> "Storage":
        return cls(
            host=os.getenv("MYSQL_HOST", "localhost"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.getenv("MYSQL_USER", "profiler"),
            password=os.getenv("MYSQL_PASSWORD", "profiler"),
            database=os.getenv("MYSQL_DATABASE", "profiler"),
        )

    # ---- conexión -------------------------------------------------------
    def connect(self):
        if self._conn is not None:
            return self._conn
        try:
            import pymysql  # noqa: WPS433
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "PyMySQL no está instalado. Usa `pip install '.[mysql]'`."
            ) from exc
        self._conn = pymysql.connect(charset="utf8mb4", autocommit=False, **self.params)
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "Storage":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def init_schema(self) -> None:
        conn = self.connect()
        with conn.cursor() as cur:
            for stmt in SCHEMA:
                cur.execute(stmt)
        conn.commit()

    # ---- escritura ------------------------------------------------------
    def save(
        self,
        profile: CollapsedProfile,
        service: str,
        lang: str = "mixed",
        captured_at: Optional[_dt.datetime] = None,
        duration_s: Optional[int] = None,
        frequency_hz: Optional[int] = None,
        label: Optional[str] = None,
    ) -> int:
        captured_at = captured_at or _dt.datetime.now()
        conn = self.connect()
        self_s, total_s = profile.function_totals()
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO profiles
                   (service, lang, captured_at, capture_date, duration_s,
                    frequency_hz, total_samples, label, collapsed)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    service, lang, captured_at, captured_at.date(), duration_s,
                    frequency_hz, profile.total_samples(), label, profile.to_text(),
                ),
            )
            profile_id = cur.lastrowid
            rows = [
                (profile_id, fn[:512], self_s.get(fn, 0), total)
                for fn, total in total_s.items()
            ]
            if rows:
                cur.executemany(
                    """INSERT INTO function_samples
                       (profile_id, `function`, self_samples, total_samples)
                       VALUES (%s,%s,%s,%s)""",
                    rows,
                )
        conn.commit()
        return profile_id

    # ---- lectura --------------------------------------------------------
    def load(self, profile_id: int) -> CollapsedProfile:
        conn = self.connect()
        with conn.cursor() as cur:
            cur.execute("SELECT collapsed FROM profiles WHERE id=%s", (profile_id,))
            row = cur.fetchone()
        if not row:
            raise KeyError(f"profile {profile_id} no existe")
        return CollapsedProfile.parse(row[0])

    def list_profiles(
        self, service: Optional[str] = None, limit: int = 50
    ) -> List[ProfileRow]:
        conn = self.connect()
        sql = (
            "SELECT id, service, lang, captured_at, capture_date, total_samples, label "
            "FROM profiles "
        )
        args: tuple = ()
        if service:
            sql += "WHERE service=%s "
            args = (service,)
        sql += "ORDER BY captured_at DESC LIMIT %s"
        args = args + (int(limit),)
        with conn.cursor() as cur:
            cur.execute(sql, args)
            return [ProfileRow(*r) for r in cur.fetchall()]

    def latest_id_for_date(
        self, service: str, date: _dt.date
    ) -> Optional[int]:
        conn = self.connect()
        with conn.cursor() as cur:
            cur.execute(
                """SELECT id FROM profiles
                   WHERE service=%s AND capture_date=%s
                   ORDER BY captured_at DESC LIMIT 1""",
                (service, date),
            )
            row = cur.fetchone()
        return row[0] if row else None

    def function_trend(
        self, service: str, function: str, limit: int = 30
    ) -> List[Tuple[_dt.date, int, float]]:
        """Histórico (fecha, total_samples, % del total) de una función."""
        conn = self.connect()
        with conn.cursor() as cur:
            cur.execute(
                """SELECT p.capture_date, fs.total_samples, p.total_samples
                   FROM function_samples fs
                   JOIN profiles p ON p.id = fs.profile_id
                   WHERE p.service=%s AND fs.`function`=%s
                   ORDER BY p.captured_at DESC LIMIT %s""",
                (service, function[:512], int(limit)),
            )
            out = []
            for date, fn_total, prof_total in cur.fetchall():
                pct = (fn_total / prof_total * 100.0) if prof_total else 0.0
                out.append((date, fn_total, pct))
            return out

    # ---- comparación ----------------------------------------------------
    def compare_ids(self, before_id: int, after_id: int) -> ProfileDiff:
        return compare(self.load(before_id), self.load(after_id))

    def compare_dates(
        self, service: str, before: _dt.date, after: _dt.date
    ) -> ProfileDiff:
        bid = self.latest_id_for_date(service, before)
        aid = self.latest_id_for_date(service, after)
        if bid is None:
            raise KeyError(f"sin captura de {service} en {before}")
        if aid is None:
            raise KeyError(f"sin captura de {service} en {after}")
        return self.compare_ids(bid, aid)
