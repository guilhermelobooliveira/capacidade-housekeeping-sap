"""Interface de linha de comando da demonstração."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from .analysis import DataError, analyze, load_snapshots


def _format_number(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "indisponível"
    return f"{value:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _render_text(results, horizon: float) -> str:
    lines = [
        "ANÁLISE OFFLINE DE CAPACIDADE — DADOS DEMONSTRATIVOS",
        f"Horizonte linear: {_format_number(horizon)} meses | Tendência calculada somente com snapshots disponíveis.",
        "Sinais são indicadores configuráveis para revisão, não alertas SAP nem garantias.",
    ]
    for system in results:
        lines.extend(
            [
                "",
                f"Sistema: {system.system} | snapshots: {system.snapshots} "
                f"({system.first_date} a {system.latest_date})",
                "Recurso | observado | capacidade | limiar | sinal | tendência/mês | projeção no horizonte",
            ]
        )
        for item in system.resources:
            if item.monthly_change is None:
                trend = item.trend
                projection = "indisponível"
            else:
                trend = f"{item.trend} {_format_number(item.monthly_change)} {item.unit}/mês"
                projection = (
                    f"{_format_number(item.projected_used)} {item.unit} "
                    f"({_format_number(item.projected_pct)}%)"
                )
            lines.append(
                f"{item.name} | {_format_number(item.used)} {item.unit} "
                f"({_format_number(item.used_pct)}%) | {_format_number(item.capacity)} {item.unit} | "
                f"{_format_number(item.threshold_pct)}% | {item.status} | {trend} | {projection}"
            )
            if item.months_to_threshold is not None:
                when = "já atingido" if item.months_to_threshold == 0 else f"em ~{_format_number(item.months_to_threshold)} meses"
                lines.append(f"  Estimativa linear até o limiar: {when} (se tendência e capacidade persistirem).")
        lines.append(f"Housekeeping: {system.housekeeping_note}")
    lines.extend(
        [
            "",
            "Limitações: projeção linear descritiva; capacidade tratada como constante no horizonte;",
            "sem sazonalidade, causa-raiz, coleta SAP, monitoramento em tempo real ou exclusão de arquivos.",
        ]
    )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="capacidade-housekeeping",
        description="Analisa snapshots CSV locais e sintéticos; não acessa SAP nem modifica arquivos.",
    )
    parser.add_argument("csv", help="caminho do CSV de snapshots")
    parser.add_argument("--horizon-months", type=float, default=12.0, help="horizonte linear em meses (padrão: 12)")
    parser.add_argument("--cpu-threshold", type=float, default=80.0, help="limiar de CPU p95 em %% (padrão: 80)")
    parser.add_argument("--memory-threshold", type=float, default=80.0, help="limiar de memória p95 em %% (padrão: 80)")
    parser.add_argument("--disk-threshold", type=float, default=85.0, help="limiar de disco usado em %% (padrão: 85)")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="formato da saída")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        snapshots = load_snapshots(args.csv)
        results = analyze(
            snapshots,
            cpu_threshold_pct=args.cpu_threshold,
            memory_threshold_pct=args.memory_threshold,
            disk_threshold_pct=args.disk_threshold,
            horizon_months=args.horizon_months,
        )
    except DataError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps({"horizon_months": args.horizon_months, "systems": [asdict(item) for item in results]}, ensure_ascii=False, indent=2))
    else:
        print(_render_text(results, args.horizon_months))
    return 0
