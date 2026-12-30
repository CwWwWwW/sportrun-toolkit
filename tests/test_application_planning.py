import ast
import dataclasses
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

from sportrun import autoflow, runner
from sportrun.application import batch, planning, status
from sportrun.application.results import AccountSelection, BatchPlan, StatusReport


REPO = Path(__file__).resolve().parents[1]


def test_window_state_matches_existing_contract():
    assert autoflow.window_state(datetime(2026, 12, 1, 7, 30))[0] == 'morning_now'
    assert autoflow.window_state(datetime(2026, 12, 1, 9, 0))[0] == 'health_now'
    kind, start = autoflow.window_state(datetime(2026, 12, 5, 10, 0))
    assert kind == 'wait_health' and start.weekday() == 0 and start.hour == 8 and start.minute == 30


def test_window_boundaries_are_pure():
    assert planning.in_health_window(datetime(2026, 12, 1, 8, 30).timestamp()) is True
    assert planning.in_health_window(datetime(2026, 12, 1, 21, 0).timestamp()) is False
    assert planning.in_morning_window(datetime(2026, 12, 1, 7, 0).timestamp()) is True
    assert planning.in_morning_window(datetime(2026, 12, 7, 7, 10).timestamp()) is False


def test_duration_and_pace_planning():
    assert 460 <= runner.plan_duration(360, 1.52, 3.0, 8.0) <= 480
    assert planning.plan_duration(360, 1.52, 3.0, 8.0) == runner.plan_duration(360, 1.52, 3.0, 8.0)
    with pytest.raises(ValueError):
        planning.plan_duration(360, 1.52, 9.0, 8.0)
    assert planning.parse_pace('6:00') == 360
    for bad in ('6:60', '2:59', 'bad', '6:00:00'):
        with pytest.raises(ValueError):
            planning.parse_pace(bad)


def test_planning_module_has_no_io_dependencies():
    source = (REPO / 'src' / 'sportrun' / 'application' / 'planning.py').read_text(encoding='utf-8')
    for forbidden in ('import requests', 'subprocess', 'sqlite3', 'sportrun.db', 'sportrun.runner'):
        assert forbidden not in source


def test_application_package_has_only_stdlib_and_internal_imports_and_no_io_calls():
    application = REPO / 'src' / 'sportrun' / 'application'
    allowed_stdlib = {'__future__', 'time', 'datetime', 'dataclasses'}
    allowed_internal = {'planning', 'batch', 'results', 'status'}
    trees = {
        path.name: ast.parse(path.read_text(encoding='utf-8'))
        for path in sorted(application.glob('*.py'))
    }
    assert set(trees) == {'__init__.py', 'planning.py', 'batch.py', 'results.py', 'status.py'}
    for filename, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split('.')[0] in allowed_stdlib, (filename, alias.name)
            elif isinstance(node, ast.ImportFrom):
                assert node.level in (0, 1), (filename, node.level)
                if node.level == 1:
                    if node.module:
                        assert node.module.split('.')[0] in allowed_internal, (filename, node.module)
                    else:
                        for alias in node.names:
                            assert alias.name in allowed_internal, (filename, alias.name)
                else:
                    assert node.module and node.module.split('.')[0] in allowed_stdlib, (
                        filename, node.module,
                    )
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    assert node.func.id not in {'open', 'eval', 'exec', 'compile', '__import__'}, (
                        filename, node.func.id,
                    )
                elif isinstance(node.func, ast.Attribute):
                    is_dynamic_import = (
                        isinstance(node.func.value, ast.Name)
                        and node.func.value.id == 'importlib'
                        and node.func.attr == 'import_module'
                    )
                    assert not is_dynamic_import, (filename, node.func.attr)


def test_result_models_normalize_tuple_fields_and_are_frozen_serializable():
    openids = ['openid-a']
    selection = AccountSelection(openids, ['missing'], source='explicit')
    openids.append('openid-b')
    assert selection.openids == ('openid-a',)
    assert selection.unknown == ('missing',)
    assert selection.source == 'explicit'
    with pytest.raises(dataclasses.FrozenInstanceError):
        selection.source = 'changed'

    notes = ['first']
    plan = BatchPlan(
        'health', 'shangchuan', 360, 1.52, ('openid-a',), notes=notes,
    )
    notes.append('second')
    assert plan.accounts == ('openid-a',)
    assert plan.notes == ('first',)
    assert plan.dry_run is True
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.dry_run = False
    assert AccountSelection(iter(['openid-a'])).openids == ('openid-a',)

    report = StatusReport('health_now', '2026-12-01T09:00', warnings=['warn'])
    assert report.warnings == ('warn',)
    assert report.account_count == 0
    with pytest.raises(dataclasses.FrozenInstanceError):
        report.window = 'other'

    payload = json.loads(json.dumps(dataclasses.asdict(plan), ensure_ascii=False))
    assert payload['accounts'] == ['openid-a']
    assert payload['notes'] == ['first']
    report_payload = json.loads(json.dumps(dataclasses.asdict(report)))
    assert report_payload['warnings'] == ['warn']


@pytest.mark.parametrize('factory', [
    lambda: AccountSelection('openid-a'),
    lambda: BatchPlan('health', 'shangchuan', 360, 1.52, 'openid-a'),
    lambda: StatusReport('health_now', '2026-12-01T09:00', warnings='warn'),
])
def test_result_models_reject_strings_for_tuple_fields(factory):
    with pytest.raises(TypeError):
        factory()


def test_result_models_reject_non_string_tuple_items():
    with pytest.raises(TypeError):
        BatchPlan('health', 'shangchuan', 360, 1.52, ['openid-a', 1])
    with pytest.raises(TypeError):
        StatusReport('health_now', '2026-12-01T09:00', warnings=[1])


def test_account_selection_is_frozen_and_ambiguous_ids_fail():
    rows = [
        {'openid': 'openid-a', 'alias': 'same', 'userid': 'U1'},
        {'openid': 'openid-b', 'alias': 'same', 'userid': 'U2'},
    ]
    selection = batch.select_accounts(rows, 'U1,openid-b')
    assert isinstance(selection, AccountSelection)
    assert selection.openids == ('openid-a', 'openid-b')
    assert batch.select_accounts(rows, 'all').openids == ('openid-a', 'openid-b')
    with pytest.raises(ValueError, match='有歧义'):
        batch.select_accounts(rows, 'same')


def test_batch_plan_and_parameter_validation_are_pure():
    plan = BatchPlan('health', 'shangchuan', 360, 1.52, ('openid-a',))
    assert plan.dry_run is True and plan.accounts == ('openid-a',)
    campuses = {'shangchuan': {}}
    assert batch.validate_run_parameters('shangchuan', 360, 1.52, campuses) == ''
    assert '配速' in batch.validate_run_parameters('shangchuan', 179, 1.52, campuses)
    assert '里程' in batch.validate_run_parameters('shangchuan', 360, 1.4, campuses)
    assert '校区' in batch.validate_run_parameters('missing', 360, 1.52, campuses)


def test_run_parameter_validation_preserves_numeric_compatibility():
    campuses = {'shangchuan': {}}
    for pace in (180, 480, 360.0, Decimal('360')):
        assert batch.validate_run_parameters('shangchuan', pace, 1.5, campuses) == ''
    assert batch.validate_run_parameters('shangchuan', 360, 10, campuses) == ''
    for pace in (179, 481, '360', None, float('nan'), float('inf')):
        assert '配速' in batch.validate_run_parameters('shangchuan', pace, 1.52, campuses)
    for km in (1.4, 10.1, '5', 'bad', None, float('nan'), float('inf'), 10 ** 10000):
        assert '里程' in batch.validate_run_parameters('shangchuan', 360, km, campuses)


def test_find_account_unique_aliases_empty_and_unknown():
    rows = [
        {'openid': 'openid-a', 'alias': 'alpha', 'userid': 'U1'},
        {'openid': 'openid-b', 'alias': 'beta', 'userid': 'U2'},
    ]
    assert batch.find_account(rows, '') is None
    assert batch.find_account(rows, 'missing') is None
    assert batch.find_account(rows, 'alpha') is rows[0]
    assert batch.find_account(rows, 'U2') is rows[1]
    assert batch.find_account(rows, 'openid-a') is rows[0]
    with pytest.raises(ValueError, match='有歧义'):
        batch.find_account([
            {'openid': 'a', 'alias': '', 'userid': 'U'},
            {'openid': 'b', 'alias': '', 'userid': 'U'},
        ], 'U')


def test_offline_status_report_is_typed_and_redacted():
    report = status.build_status_report(
        datetime(2026, 12, 1, 9, 0), account_count=2,
        config={'datakey': '', 'linekey': 'x', 'openid': 'x', 'userid': 'x'},
        profile_issues=['bad'], audit_ok=False,
    )
    assert report.window == 'health_now'
    assert report.next_window.startswith('2026-12-01T09:00')
    assert report.account_count == 2
    assert 'profile_issues' in report.warnings
    assert 'audit_chain_invalid' in report.warnings
    assert 'missing_datakey' in report.warnings
