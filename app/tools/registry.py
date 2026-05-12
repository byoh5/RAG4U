from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.models import ToolCallTrace
from app.tools.postgres import JsonRow, ToolQueryParams, normalize_query_params


class ToolDatabase(Protocol):
    def get_alarm_history(self, params: ToolQueryParams) -> list[JsonRow]:
        ...

    def get_sensor_trend(self, params: ToolQueryParams) -> list[JsonRow]:
        ...

    def get_maintenance_history(self, params: ToolQueryParams) -> list[JsonRow]:
        ...

    def status(self) -> dict[str, Any]:
        ...


@dataclass(frozen=True)
class ToolExecutionResult:
    trace: ToolCallTrace
    output: str


@dataclass(frozen=True)
class DemoToolRegistry:
    db: ToolDatabase
    enabled: bool = True
    preview_rows: int = 5
    _tool_names: set[str] = field(
        default_factory=lambda: {
            "get_alarm_history",
            "get_sensor_trend",
            "get_maintenance_history",
        }
    )

    def list_tools(self) -> list[dict[str, Any]]:
        return self.openai_tool_schemas()

    def openai_tool_schemas(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "name": "get_alarm_history",
                "description": (
                    "설비의 알람 이력을 조회합니다. 최근 알람, 심각도별 알람, 특정 기간의 "
                    "알람 원인을 확인할 때 사용합니다."
                ),
                "parameters": self._base_parameters(
                    {
                        "severity": {
                            "type": ["string", "null"],
                            "description": "Optional severity filter such as LOW, MEDIUM, HIGH, CRITICAL.",
                        }
                    }
                ),
            },
            {
                "type": "function",
                "name": "get_sensor_trend",
                "description": (
                    "설비 센서값의 시간대별 추세를 조회합니다. 압력, 온도, 진동 등 센서 변화와 "
                    "알람 전후 상태를 확인할 때 사용합니다."
                ),
                "parameters": self._base_parameters(
                    {
                        "sensor_name": {
                            "type": ["string", "null"],
                            "description": "Optional sensor name filter such as pressure, temperature, vibration.",
                        },
                        "bucket_minutes": {
                            "type": ["integer", "null"],
                            "description": "Aggregation bucket size in minutes. Default is 60.",
                        },
                    }
                ),
            },
            {
                "type": "function",
                "name": "get_maintenance_history",
                "description": (
                    "설비 정비 이력을 조회합니다. 최근 정비, 작업 상태, 작업 유형과 알람의 "
                    "관계를 확인할 때 사용합니다."
                ),
                "parameters": self._base_parameters(
                    {
                        "work_type": {
                            "type": ["string", "null"],
                            "description": "Optional work type filter such as inspection, repair, replacement.",
                        },
                        "status": {
                            "type": ["string", "null"],
                            "description": "Optional status filter such as open, in_progress, closed.",
                        },
                    }
                ),
            },
        ]

    def execute(self, name: str, arguments: dict[str, Any] | str | None) -> ToolCallTrace:
        return self.execute_with_output(name, arguments).trace

    def execute_with_output(
        self, name: str, arguments: dict[str, Any] | str | None
    ) -> ToolExecutionResult:
        started = time.perf_counter()
        parsed_arguments = self._parse_arguments(arguments)
        if not self.enabled:
            return self._error_result(name, parsed_arguments, "Agent DB tools are disabled.", started)
        if name not in self._tool_names:
            return self._error_result(name, parsed_arguments, f"Unsupported tool: {name}", started)

        try:
            params = normalize_query_params(parsed_arguments)
            rows = self._execute_rows(name, params)
            preview = rows[: self.preview_rows]
            trace = ToolCallTrace(
                name=name,
                arguments=parsed_arguments,
                status="ok",
                row_count=len(rows),
                result_preview=preview,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
            return ToolExecutionResult(
                trace=trace,
                output=json.dumps(
                    {"status": "ok", "row_count": len(rows), "rows": rows},
                    ensure_ascii=False,
                    default=str,
                ),
            )
        except Exception as exc:
            return self._error_result(name, parsed_arguments, str(exc), started)

    def db_status(self) -> dict[str, Any]:
        if not self.enabled:
            return {"connected": False, "enabled": False, "error": "Agent DB tools are disabled."}
        try:
            status = self.db.status()
            status["enabled"] = True
            return status
        except Exception as exc:
            return {"connected": False, "enabled": True, "error": str(exc)}

    def _execute_rows(self, name: str, params: ToolQueryParams) -> list[JsonRow]:
        if name == "get_alarm_history":
            return self.db.get_alarm_history(params)
        if name == "get_sensor_trend":
            return self.db.get_sensor_trend(params)
        if name == "get_maintenance_history":
            return self.db.get_maintenance_history(params)
        raise ValueError(f"Unsupported tool: {name}")

    @staticmethod
    def _parse_arguments(arguments: dict[str, Any] | str | None) -> dict[str, Any]:
        if arguments is None:
            return {}
        if isinstance(arguments, dict):
            return arguments
        parsed = json.loads(arguments or "{}")
        if not isinstance(parsed, dict):
            raise ValueError("Tool arguments must be a JSON object.")
        return parsed

    @staticmethod
    def _base_parameters(extra_properties: dict[str, Any]) -> dict[str, Any]:
        properties: dict[str, Any] = {
            "asset": {
                "type": ["string", "null"],
                "description": "Optional asset id or asset name, for example P-101.",
            },
            "start_time": {
                "type": ["string", "null"],
                "description": "Optional ISO-8601 start time. Defaults to 7 days before end_time.",
            },
            "end_time": {
                "type": ["string", "null"],
                "description": "Optional ISO-8601 end time. Defaults to now.",
            },
            "limit": {
                "type": ["integer", "null"],
                "description": "Maximum rows to return. Clamped between 1 and 100.",
            },
        }
        properties.update(extra_properties)
        return {
            "type": "object",
            "properties": properties,
            "required": list(properties.keys()),
            "additionalProperties": False,
        }

    @staticmethod
    def _error_result(
        name: str,
        arguments: dict[str, Any],
        error: str,
        started: float,
    ) -> ToolExecutionResult:
        trace = ToolCallTrace(
            name=name,
            arguments=arguments,
            status="error",
            row_count=0,
            result_preview=[],
            latency_ms=int((time.perf_counter() - started) * 1000),
            error=error,
        )
        return ToolExecutionResult(
            trace=trace,
            output=json.dumps({"status": "error", "error": error}, ensure_ascii=False),
        )
