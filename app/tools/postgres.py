from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

JsonRow = dict[str, Any]


@dataclass(frozen=True)
class ToolQueryParams:
    asset: str | None = None
    severity: str | None = None
    sensor_name: str | None = None
    work_type: str | None = None
    status: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    limit: int = 20
    bucket_minutes: int = 60


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_datetime(value: Any) -> datetime | None:
    text = _clean_text(value)
    if not text:
        return None
    normalized = text.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(parsed, maximum))


def normalize_query_params(arguments: dict[str, Any]) -> ToolQueryParams:
    end_time = _parse_datetime(arguments.get("end_time")) or datetime.now(UTC)
    start_time = _parse_datetime(arguments.get("start_time")) or end_time - timedelta(days=7)
    if start_time > end_time:
        start_time, end_time = end_time, start_time
    return ToolQueryParams(
        asset=_clean_text(arguments.get("asset")),
        severity=(_clean_text(arguments.get("severity")) or "").upper() or None,
        sensor_name=_clean_text(arguments.get("sensor_name")),
        work_type=_clean_text(arguments.get("work_type")),
        status=(_clean_text(arguments.get("status")) or "").lower() or None,
        start_time=start_time,
        end_time=end_time,
        limit=_clamp_int(arguments.get("limit"), default=20, minimum=1, maximum=100),
        bucket_minutes=_clamp_int(
            arguments.get("bucket_minutes"), default=60, minimum=1, maximum=1440
        ),
    )


class PostgresToolDatabase:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def _connect(self):
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError("Postgres tool database requires the psycopg package") from exc
        return psycopg.connect(self.dsn, row_factory=dict_row)

    def status(self) -> dict[str, Any]:
        table_names = ["assets", "alarm_events", "sensor_readings", "maintenance_records"]
        with self._connect() as conn, conn.cursor() as cur:
            tables: dict[str, int | None] = {}
            for table_name in table_names:
                cur.execute(
                    """
                        SELECT to_regclass(%s) IS NOT NULL AS exists
                        """,
                    (f"public.{table_name}",),
                )
                exists = bool(cur.fetchone()["exists"])
                if not exists:
                    tables[table_name] = None
                    continue
                cur.execute(f"SELECT COUNT(*) AS count FROM {table_name}")
                tables[table_name] = int(cur.fetchone()["count"])
        return {"connected": True, "tables": tables}

    def get_alarm_history(self, params: ToolQueryParams) -> list[JsonRow]:
        sql = """
            SELECT
                e.id,
                e.asset_id,
                a.asset_name,
                e.alarm_code,
                e.severity,
                e.message,
                e.status,
                e.occurred_at,
                e.cleared_at
            FROM alarm_events e
            JOIN assets a ON a.asset_id = e.asset_id
            WHERE (%(asset)s::text IS NULL OR e.asset_id ILIKE %(asset_like)s OR a.asset_name ILIKE %(asset_like)s)
              AND (%(severity)s::text IS NULL OR e.severity = %(severity)s)
              AND e.occurred_at BETWEEN %(start_time)s AND %(end_time)s
            ORDER BY e.occurred_at DESC
            LIMIT %(limit)s
        """
        return self._fetch_rows(sql, self._params(params))

    def get_sensor_trend(self, params: ToolQueryParams) -> list[JsonRow]:
        sql = """
            SELECT
                r.asset_id,
                a.asset_name,
                r.sensor_name,
                date_bin((%(bucket_minutes)s::text || ' minutes')::interval, r.recorded_at, TIMESTAMPTZ '2000-01-01') AS bucket_start,
                ROUND(AVG(r.value)::numeric, 3) AS avg_value,
                ROUND(MIN(r.value)::numeric, 3) AS min_value,
                ROUND(MAX(r.value)::numeric, 3) AS max_value,
                MAX(r.unit) AS unit,
                COUNT(*) AS sample_count
            FROM sensor_readings r
            JOIN assets a ON a.asset_id = r.asset_id
            WHERE (%(asset)s::text IS NULL OR r.asset_id ILIKE %(asset_like)s OR a.asset_name ILIKE %(asset_like)s)
              AND (%(sensor_name)s::text IS NULL OR r.sensor_name ILIKE %(sensor_like)s)
              AND r.recorded_at BETWEEN %(start_time)s AND %(end_time)s
            GROUP BY r.asset_id, a.asset_name, r.sensor_name, bucket_start
            ORDER BY bucket_start DESC, r.sensor_name
            LIMIT %(limit)s
        """
        return self._fetch_rows(sql, self._params(params))

    def get_maintenance_history(self, params: ToolQueryParams) -> list[JsonRow]:
        sql = """
            SELECT
                m.id,
                m.asset_id,
                a.asset_name,
                m.work_order,
                m.work_type,
                m.status,
                m.description,
                m.started_at,
                m.completed_at,
                m.technician
            FROM maintenance_records m
            JOIN assets a ON a.asset_id = m.asset_id
            WHERE (%(asset)s::text IS NULL OR m.asset_id ILIKE %(asset_like)s OR a.asset_name ILIKE %(asset_like)s)
              AND (%(work_type)s::text IS NULL OR m.work_type ILIKE %(work_type_like)s)
              AND (%(status)s::text IS NULL OR m.status = %(status)s)
              AND m.started_at BETWEEN %(start_time)s AND %(end_time)s
            ORDER BY m.started_at DESC
            LIMIT %(limit)s
        """
        return self._fetch_rows(sql, self._params(params))

    def _fetch_rows(self, sql: str, params: dict[str, Any]) -> list[JsonRow]:
        with self._connect() as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
        return [self._json_safe_row(row) for row in rows]

    @staticmethod
    def _params(params: ToolQueryParams) -> dict[str, Any]:
        asset_like = f"%{params.asset}%" if params.asset else None
        sensor_like = f"%{params.sensor_name}%" if params.sensor_name else None
        work_type_like = f"%{params.work_type}%" if params.work_type else None
        return {
            "asset": params.asset,
            "asset_like": asset_like,
            "severity": params.severity,
            "sensor_name": params.sensor_name,
            "sensor_like": sensor_like,
            "work_type": params.work_type,
            "work_type_like": work_type_like,
            "status": params.status,
            "start_time": params.start_time,
            "end_time": params.end_time,
            "limit": params.limit,
            "bucket_minutes": params.bucket_minutes,
        }

    @staticmethod
    def _json_safe_row(row: JsonRow) -> JsonRow:
        safe: JsonRow = {}
        for key, value in row.items():
            if isinstance(value, datetime):
                safe[key] = value.isoformat()
            else:
                safe[key] = value
        return safe
