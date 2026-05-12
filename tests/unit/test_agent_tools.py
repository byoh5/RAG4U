from __future__ import annotations

from app.tools.postgres import ToolQueryParams, normalize_query_params
from app.tools.registry import DemoToolRegistry


class FakeToolDatabase:
    def __init__(self):
        self.calls = []

    def get_alarm_history(self, params: ToolQueryParams):
        self.calls.append(("get_alarm_history", params))
        return [
            {
                "asset_id": "P-101",
                "asset_name": "Primary Pump P-101",
                "severity": "HIGH",
                "message": "Discharge pressure high",
            }
        ]

    def get_sensor_trend(self, params: ToolQueryParams):
        self.calls.append(("get_sensor_trend", params))
        return [{"asset_id": "P-101", "sensor_name": "pressure", "avg_value": 7.2}]

    def get_maintenance_history(self, params: ToolQueryParams):
        self.calls.append(("get_maintenance_history", params))
        return [{"asset_id": "P-101", "work_type": "inspection", "status": "closed"}]

    def status(self):
        return {"connected": True, "tables": {"alarm_events": 1}}


def test_normalize_query_params_clamps_limit_and_preserves_filters():
    params = normalize_query_params(
        {
            "asset": " P-101 ",
            "severity": "high",
            "limit": 500,
            "bucket_minutes": 0,
        }
    )

    assert params.asset == "P-101"
    assert params.severity == "HIGH"
    assert params.limit == 100
    assert params.bucket_minutes == 1


def test_tool_registry_runs_named_read_only_tool_with_trace():
    db = FakeToolDatabase()
    registry = DemoToolRegistry(db=db, enabled=True)

    trace = registry.execute("get_alarm_history", {"asset": "P-101", "severity": "high"})

    assert trace.name == "get_alarm_history"
    assert trace.status == "ok"
    assert trace.row_count == 1
    assert trace.result_preview[0]["asset_id"] == "P-101"
    assert db.calls[0][0] == "get_alarm_history"


def test_tool_registry_returns_error_trace_for_unknown_tool():
    registry = DemoToolRegistry(db=FakeToolDatabase(), enabled=True)

    trace = registry.execute("drop_table", {})

    assert trace.name == "drop_table"
    assert trace.status == "error"
    assert trace.row_count == 0
    assert "Unsupported tool" in str(trace.error)


def test_openai_tool_schema_is_strict_compatible_with_nullable_optionals():
    registry = DemoToolRegistry(db=FakeToolDatabase(), enabled=True)

    schema = registry.openai_tool_schemas()[0]["parameters"]

    assert "asset" in schema["required"]
    assert schema["properties"]["asset"]["type"] == ["string", "null"]
    assert schema["additionalProperties"] is False
