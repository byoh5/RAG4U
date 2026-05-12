from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import load_dotenv

DEFAULT_DSN = "postgresql://rag4u:rag4u@localhost:5433/rag4u_tools"


def main() -> None:
    load_dotenv()
    dsn = os.getenv("APP_TOOL_DB_URL", DEFAULT_DSN)
    try:
        import psycopg
    except ImportError as exc:
        raise SystemExit("Install psycopg first: pip install -r requirements-dev.txt") from exc

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS assets (
                    asset_id TEXT PRIMARY KEY,
                    asset_name TEXT NOT NULL,
                    asset_type TEXT NOT NULL,
                    location TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alarm_events (
                    id BIGSERIAL PRIMARY KEY,
                    asset_id TEXT NOT NULL REFERENCES assets(asset_id),
                    alarm_code TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    message TEXT NOT NULL,
                    status TEXT NOT NULL,
                    occurred_at TIMESTAMPTZ NOT NULL,
                    cleared_at TIMESTAMPTZ
                );

                CREATE TABLE IF NOT EXISTS sensor_readings (
                    id BIGSERIAL PRIMARY KEY,
                    asset_id TEXT NOT NULL REFERENCES assets(asset_id),
                    sensor_name TEXT NOT NULL,
                    value DOUBLE PRECISION NOT NULL,
                    unit TEXT NOT NULL,
                    recorded_at TIMESTAMPTZ NOT NULL
                );

                CREATE TABLE IF NOT EXISTS maintenance_records (
                    id BIGSERIAL PRIMARY KEY,
                    asset_id TEXT NOT NULL REFERENCES assets(asset_id),
                    work_order TEXT NOT NULL,
                    work_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    description TEXT NOT NULL,
                    started_at TIMESTAMPTZ NOT NULL,
                    completed_at TIMESTAMPTZ,
                    technician TEXT NOT NULL
                );

                TRUNCATE maintenance_records, sensor_readings, alarm_events, assets
                RESTART IDENTITY;
                """
            )
            cur.execute(
                """
                INSERT INTO assets (asset_id, asset_name, asset_type, location) VALUES
                    ('P-101', 'Primary Pump P-101', 'pump', 'Line A'),
                    ('C-201', 'Cooling Compressor C-201', 'compressor', 'Utility Room'),
                    ('HX-301', 'Heat Exchanger HX-301', 'heat_exchanger', 'Line B');

                INSERT INTO alarm_events (
                    asset_id, alarm_code, severity, message, status, occurred_at, cleared_at
                ) VALUES
                    ('P-101', 'P_HIGH', 'HIGH', 'Discharge pressure exceeded operating band.', 'cleared', now() - interval '5 hours', now() - interval '4 hours 20 minutes'),
                    ('P-101', 'VIB_WARN', 'MEDIUM', 'Pump vibration increased above warning threshold.', 'active', now() - interval '90 minutes', NULL),
                    ('P-101', 'FLOW_LOW', 'LOW', 'Flow dropped below expected value during startup.', 'cleared', now() - interval '3 days', now() - interval '2 days 23 hours'),
                    ('C-201', 'TEMP_HIGH', 'CRITICAL', 'Compressor outlet temperature reached trip threshold.', 'active', now() - interval '2 hours', NULL),
                    ('HX-301', 'DP_HIGH', 'HIGH', 'Differential pressure suggests fouling.', 'cleared', now() - interval '1 day', now() - interval '23 hours');

                INSERT INTO sensor_readings (asset_id, sensor_name, value, unit, recorded_at) VALUES
                    ('P-101', 'pressure', 5.8, 'bar', now() - interval '8 hours'),
                    ('P-101', 'pressure', 6.4, 'bar', now() - interval '6 hours'),
                    ('P-101', 'pressure', 7.7, 'bar', now() - interval '5 hours'),
                    ('P-101', 'pressure', 7.2, 'bar', now() - interval '4 hours'),
                    ('P-101', 'vibration', 2.1, 'mm/s', now() - interval '6 hours'),
                    ('P-101', 'vibration', 4.8, 'mm/s', now() - interval '90 minutes'),
                    ('C-201', 'temperature', 82.0, 'C', now() - interval '4 hours'),
                    ('C-201', 'temperature', 98.0, 'C', now() - interval '2 hours'),
                    ('HX-301', 'differential_pressure', 1.1, 'bar', now() - interval '2 days'),
                    ('HX-301', 'differential_pressure', 1.9, 'bar', now() - interval '1 day');

                INSERT INTO maintenance_records (
                    asset_id, work_order, work_type, status, description,
                    started_at, completed_at, technician
                ) VALUES
                    ('P-101', 'WO-1001', 'inspection', 'closed', 'Checked pump seal and lubrication after pressure alarm.', now() - interval '4 days', now() - interval '4 days' + interval '2 hours', 'Kim'),
                    ('P-101', 'WO-1007', 'repair', 'in_progress', 'Inspecting vibration source and coupling alignment.', now() - interval '1 hour', NULL, 'Lee'),
                    ('C-201', 'WO-1005', 'repair', 'open', 'Compressor high temperature investigation requested.', now() - interval '90 minutes', NULL, 'Park'),
                    ('HX-301', 'WO-0998', 'cleaning', 'closed', 'Performed exchanger backflush after high differential pressure.', now() - interval '20 hours', now() - interval '18 hours', 'Choi');
                """
            )
        conn.commit()

    print("Seeded demo tool database.")


if __name__ == "__main__":
    main()
