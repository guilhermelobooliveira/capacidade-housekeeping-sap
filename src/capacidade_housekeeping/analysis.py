"""Leitura, validação e análise transparente de snapshots sintéticos."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterable

DAYS_PER_MONTH = 30.4375
REQUIRED_COLUMNS = (
    "date",
    "system",
    "cpu_cores",
    "cpu_p95_pct",
    "memory_gb",
    "memory_p95_pct",
    "disk_gb",
    "disk_used_gb",
)


class DataError(ValueError):
    """Erro em arquivo ou parâmetro de entrada, apresentado sem traceback."""


@dataclass(frozen=True)
class Snapshot:
    date: date
    system: str
    cpu_cores: float
    cpu_p95_pct: float
    memory_gb: float
    memory_p95_pct: float
    disk_gb: float
    disk_used_gb: float


@dataclass(frozen=True)
class ResourceResult:
    name: str
    unit: str
    capacity: float
    used: float
    used_pct: float
    threshold_pct: float
    status: str
    monthly_change: float | None
    trend: str
    projected_used: float | None
    projected_pct: float | None
    months_to_threshold: float | None


@dataclass(frozen=True)
class SystemResult:
    system: str
    snapshots: int
    first_date: str
    latest_date: str
    resources: tuple[ResourceResult, ...]
    housekeeping_note: str


def _number(row: dict[str, str], field: str, line: int) -> float:
    raw = (row.get(field) or "").strip()
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise DataError(f"Linha {line}: '{field}' deve ser um número; recebido {raw!r}.") from exc
    if not math.isfinite(value):
        raise DataError(f"Linha {line}: '{field}' precisa ser um número finito.")
    if value < 0:
        raise DataError(f"Linha {line}: '{field}' não pode ser negativo.")
    return value


def load_snapshots(path: str | Path) -> list[Snapshot]:
    """Carrega CSV UTF-8 (com ou sem BOM) e recusa dados ambíguos/inválidos."""
    file_path = Path(path)
    try:
        handle = file_path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise DataError(f"Não foi possível abrir '{file_path}': {exc.strerror or exc}.") from exc

    with handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        missing = [column for column in REQUIRED_COLUMNS if column not in columns]
        if missing:
            raise DataError("Colunas obrigatórias ausentes: " + ", ".join(missing) + ".")
        snapshots: list[Snapshot] = []
        seen: set[tuple[str, date]] = set()
        for line, row in enumerate(reader, start=2):
            if not row or all(not (value or "").strip() for value in row.values()):
                continue
            system = (row.get("system") or "").strip()
            if not system:
                raise DataError(f"Linha {line}: 'system' não pode ficar vazio.")
            try:
                snapshot_date = date.fromisoformat((row.get("date") or "").strip())
            except ValueError as exc:
                raise DataError(f"Linha {line}: 'date' deve estar no formato AAAA-MM-DD.") from exc
            key = (system, snapshot_date)
            if key in seen:
                raise DataError(f"Linha {line}: snapshot duplicado para {system} em {snapshot_date}.")
            seen.add(key)
            values = {name: _number(row, name, line) for name in REQUIRED_COLUMNS[2:]}
            for field in ("cpu_cores", "memory_gb", "disk_gb"):
                if values[field] <= 0:
                    raise DataError(f"Linha {line}: '{field}' precisa ser maior que zero.")
            for field in ("cpu_p95_pct", "memory_p95_pct"):
                if values[field] > 100:
                    raise DataError(f"Linha {line}: '{field}' deve estar entre 0 e 100.")
            if values["disk_used_gb"] > values["disk_gb"]:
                raise DataError(f"Linha {line}: 'disk_used_gb' não pode superar 'disk_gb'.")
            snapshots.append(Snapshot(snapshot_date, system, **values))

    if not snapshots:
        raise DataError("O CSV não contém snapshots para analisar.")
    return sorted(snapshots, key=lambda item: (item.system.casefold(), item.date))


def _linear_trend(points: list[tuple[date, float]]) -> float | None:
    """Inclinação OLS em unidades/mês, com x relativo à primeira observação."""
    if len(points) < 2:
        return None
    origin = points[0][0]
    xs = [(point_date - origin).days / DAYS_PER_MONTH for point_date, _ in points]
    ys = [value for _, value in points]
    x_mean = sum(xs) / len(xs)
    y_mean = sum(ys) / len(ys)
    denominator = sum((x - x_mean) ** 2 for x in xs)
    if denominator == 0:
        return None
    return sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / denominator


def _analyze_resource(
    name: str,
    unit: str,
    capacity: float,
    used_points: list[tuple[date, float]],
    threshold_pct: float,
    horizon_months: float,
) -> ResourceResult:
    latest_used = used_points[-1][1]
    used_pct = latest_used / capacity * 100
    target = capacity * threshold_pct / 100
    slope = _linear_trend(used_points)

    if used_pct >= threshold_pct:
        status = "LIMIAR ATINGIDO"
    elif slope is not None and slope > 0 and (target - latest_used) / slope <= horizon_months:
        status = "LIMIAR PROJETADO NO HORIZONTE"
    else:
        status = "ABAIXO DO LIMIAR"

    if slope is None:
        trend = "indisponível (menos de 2 datas distintas)"
        projected_used = projected_pct = months_to_threshold = None
    else:
        trend = "crescimento" if slope > 1e-9 else "redução" if slope < -1e-9 else "estável"
        projected_used = max(0.0, latest_used + slope * horizon_months)
        projected_pct = projected_used / capacity * 100
        if used_pct >= threshold_pct:
            months_to_threshold = 0.0
        elif slope > 0:
            months_to_threshold = (target - latest_used) / slope
        else:
            months_to_threshold = None

    return ResourceResult(
        name=name,
        unit=unit,
        capacity=capacity,
        used=latest_used,
        used_pct=used_pct,
        threshold_pct=threshold_pct,
        status=status,
        monthly_change=slope,
        trend=trend,
        projected_used=projected_used,
        projected_pct=projected_pct,
        months_to_threshold=months_to_threshold,
    )


def analyze(
    snapshots: Iterable[Snapshot],
    *,
    cpu_threshold_pct: float = 80.0,
    memory_threshold_pct: float = 80.0,
    disk_threshold_pct: float = 85.0,
    horizon_months: float = 12.0,
) -> list[SystemResult]:
    """Analisa capacidade observada e projeção linear descritiva por sistema."""
    for name, value in (
        ("limiar de CPU", cpu_threshold_pct),
        ("limiar de memória", memory_threshold_pct),
        ("limiar de disco", disk_threshold_pct),
    ):
        if not math.isfinite(value) or not 0 < value <= 100:
            raise DataError(f"O {name} deve ser finito, maior que 0 e no máximo 100%.")
    if not math.isfinite(horizon_months) or horizon_months <= 0:
        raise DataError("O horizonte deve ser finito e maior que zero mês.")

    groups: dict[str, list[Snapshot]] = {}
    for snapshot in snapshots:
        groups.setdefault(snapshot.system, []).append(snapshot)
    if not groups:
        raise DataError("Não há snapshots para analisar.")

    results = []
    for system in sorted(groups, key=str.casefold):
        history = sorted(groups[system], key=lambda item: item.date)
        latest = history[-1]
        resources = (
            _analyze_resource(
                "CPU p95", "vCPU", latest.cpu_cores,
                [(item.date, item.cpu_cores * item.cpu_p95_pct / 100) for item in history],
                cpu_threshold_pct, horizon_months,
            ),
            _analyze_resource(
                "Memória p95", "GB", latest.memory_gb,
                [(item.date, item.memory_gb * item.memory_p95_pct / 100) for item in history],
                memory_threshold_pct, horizon_months,
            ),
            _analyze_resource(
                "Disco utilizado", "GB", latest.disk_gb,
                [(item.date, item.disk_used_gb) for item in history],
                disk_threshold_pct, horizon_months,
            ),
        )
        disk = resources[2]
        if disk.status != "ABAIXO DO LIMIAR":
            note = (
                "Revisão prioritária, manual: validar crescimento e retenção aprovada; "
                "identificar proprietário e criticidade; confirmar backup, política e janela "
                "com a equipe responsável. Nenhum arquivo é selecionado ou removido."
            )
        else:
            note = (
                "Revisão preventiva, manual: acompanhar tendência de disco e conferir "
                "retenção aprovada, proprietário e backup antes de qualquer ação. "
                "Nenhum arquivo é selecionado ou removido."
            )
        results.append(
            SystemResult(
                system=system,
                snapshots=len(history),
                first_date=history[0].date.isoformat(),
                latest_date=latest.date.isoformat(),
                resources=resources,
                housekeeping_note=note,
            )
        )
    return results
