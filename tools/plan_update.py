"""Plan de descarga reproducible. No consulta ASFI ni publica datos."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build_plan(mode: str, as_of: dt.date, selected: list[str] | None = None):
    config = json.loads((ROOT / 'config/actualizacion.json').read_text(encoding='utf-8'))
    policy = json.loads((ROOT / 'schemas/Politica_actualizacion.json').read_text(encoding='utf-8'))
    if mode not in ('daily', 'full'):
        raise ValueError('Modo desconocido')
    if config['stage'] != 'design_only' or config['automation_enabled'] or config['schedule_proposal']['enabled']:
        raise ValueError('Este planificador corresponde al diseño sin programación activa')
    window = config['selection']['daily_window_days']
    if window != policy['update']['daily_window_days'] or window < 1:
        raise ValueError('Ventana incompatible con la política del contrato')
    if config['schedule_proposal']['full_reconciliation_max_interval_days'] != policy['update']['full_reconciliation_interval_days']:
        raise ValueError('Intervalo de conciliación incompatible con el contrato')
    if config['publication']['allow_partial'] or config['preservation']['delete_missing_old_rows']:
        raise ValueError('Configuración incompatible con la conservación del conjunto')
    if config['publication']['size_budget_bytes'] != policy['publish']['size_budget_bytes']:
        raise ValueError('Presupuesto incompatible con el contrato')
    with (ROOT / 'registry/Registro_fondos.csv').open(encoding='utf-8-sig', newline='') as stream:
        funds = list(csv.DictReader(stream, delimiter=';'))
    ids = [f['fund_id'] for f in funds]
    if len(ids) != len(set(ids)):
        raise ValueError('Identidades duplicadas en el registro')
    wanted = set(selected) if selected else set(ids)
    if wanted - set(ids):
        raise ValueError('Fondos desconocidos: ' + ', '.join(sorted(wanted - set(ids))))
    if selected and len(selected) != len(wanted):
        raise ValueError('Selección con fondos repetidos')
    tasks, deferred, without_history = [], [], []
    origin = dt.date.fromisoformat(config['source']['first_history_date'])
    for fund in funds:
        fund_id = fund['fund_id']
        if fund_id not in wanted:
            continue
        if fund['history_status'] != 'available':
            without_history.append(fund_id)
            continue
        last = dt.date.fromisoformat(fund['last_observation_date'])
        if last > as_of:
            raise ValueError('Fecha del plan anterior al último dato de ' + fund_id)
        if mode == 'daily' and fund['reporting_status'] != 'reporting_at_reference_cutoff':
            deferred.append(fund_id)
            continue
        proposed_start = origin if mode == 'full' else max(origin, last - dt.timedelta(days=window - 1))
        effective_start = proposed_start if config['source']['date_filters_verified'] else origin
        tasks.append({
            'fund_id': fund_id,
            'last_known_observation_date': last.isoformat(),
            'proposed_start_if_filters_verified': proposed_start.isoformat(),
            'effective_start_under_current_design': effective_start.isoformat(),
            'end_date': as_of.isoformat(),
            'all_source_classes': True,
            'reason': 'full_reconciliation' if mode == 'full' else 'reporting_fund_with_overlap'
        })
    return {
        'design_version': config['design_version'],
        'mode': mode,
        'as_of': as_of.isoformat(),
        'plan_only': True,
        'source_contacted': False,
        'can_publish': False,
        'scheduled': False,
        'registry_is_baseline_not_live_catalog': True,
        'live_catalog_discovery_required_before_collection': True,
        'source_filter_fallback': config['source']['fallback'],
        'funds_to_export_count': len(tasks),
        'funds_to_export': tasks,
        'historical_funds_deferred_until_full': deferred,
        'without_history_to_rediscover': without_history,
        'activation_gates': config['activation_gates']
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('daily', 'full'), default='daily')
    parser.add_argument('--as-of', type=dt.date.fromisoformat,
                        default=(dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=4)).date())
    parser.add_argument('--funds', help='Códigos separados por comas; omitir para usar todo el registro')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    selected = [v.strip().upper() for v in args.funds.split(',')] if args.funds else None
    try:
        plan = build_plan(args.mode, args.as_of, selected)
    except ValueError as exc:
        parser.error(str(exc))
    content = json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content, encoding='utf-8')
    print(f"Plan {args.mode}: {plan['funds_to_export_count']} fondos; "
          f"{len(plan['historical_funds_deferred_until_full'])} históricos diferidos; "
          f"{len(plan['without_history_to_rediscover'])} sin historia. "
          'ASFI no consultada. Sin descarga, publicación ni programación activa.')


if __name__ == '__main__':
    main()
