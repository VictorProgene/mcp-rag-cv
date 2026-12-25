"""Observabilidade do servidor MCP: métricas e logs com OpenTelemetry.

Envia tudo ao Collector (docker-compose-obs.yml). Se ele estiver
desligado, os dados são descartados e as tools continuam funcionando.
Com a variável OTEL_SDK_DISABLED=true (usada nos testes), nada é enviado.

O que NUNCA vai para cá: a pergunta, a resposta e o conteúdo do currículo.
"""

import logging
import os
import time
from functools import wraps

from opentelemetry import metrics
from opentelemetry.exporter.otlp.proto.grpc.log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import (
    OTLPMetricExporter,
)
from opentelemetry.logs import SeverityNumber
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource

COLLECTOR_URL = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:4317")
# Sem o Collector, a biblioteca avisaria a cada tentativa de envio.
logging.getLogger("opentelemetry").setLevel(logging.CRITICAL)

_resource = Resource.create({"service.name": "cv-mcp"})
_provider = MeterProvider(
    resource=_resource,
    metric_readers=[
        PeriodicExportingMetricReader(
            OTLPMetricExporter(endpoint=COLLECTOR_URL, insecure=True, timeout=2),
            export_interval_millis=5000,
        )
    ],
)
# Vale para o programa todo: é assim que o rag/search.py envia as dele.
metrics.set_meter_provider(_provider)
_meter = _provider.get_meter("cv-mcp")

_log_provider = LoggerProvider(resource=_resource)
_log_provider.add_log_record_processor(
    BatchLogRecordProcessor(
        OTLPLogExporter(endpoint=COLLECTOR_URL, insecure=True, timeout=2)
    )
)
_logger = _log_provider.get_logger("cv-mcp")

# Contadores só sobem. No Prometheus viram mcp_tool_calls_total e
# mcp_tool_errors_total.
calls = _meter.create_counter("mcp.tool.calls")
errors = _meter.create_counter("mcp.tool.errors")
# O histograma conta quantas chamadas caíram em cada faixa de tempo (em
# segundos). No Prometheus vira mcp_tool_duration_seconds.
duration = _meter.create_histogram(
    "mcp.tool.duration",
    unit="s",
    explicit_bucket_boundaries_advisory=[
        0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60,
    ],
)


def log_error(tool: str, exc: Exception) -> None:
    """Envia ao Loki o que falhou: a tool, o tipo do erro e a mensagem."""
    _logger.emit(
        severity_number=SeverityNumber.ERROR,
        severity_text="ERROR",
        body=f"{type(exc).__name__}: {exc}"[:500],
        attributes={"tool": tool, "error_type": type(exc).__name__},
    )


def measured(func):
    """Mede uma tool: conta chamadas e erros e registra a duração."""
    tool = {"tool": func.__name__}
    # Começa em zero, para a primeira chamada já aparecer como aumento.
    calls.add(0, tool)
    errors.add(0, tool)

    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            errors.add(1, tool)
            log_error(func.__name__, exc)
            raise
        finally:
            calls.add(1, tool)
            duration.record(time.perf_counter() - start, tool)  # A) registra a duração

    return wrapper