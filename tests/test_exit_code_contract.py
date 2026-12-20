import builtins

import pytest

from sportrun import cli_runtime, errors, shell_ui


@pytest.mark.parametrize('code, expected, output', [
    (None, 0, ''),
    (0, 0, ''),
    (7, 7, ''),
    ('message', 1, 'message\n'),
    (ValueError('private'), 1, 'ValueError\n'),
])
def test_exit_code_contract_is_shared(code, expected, output, capsys):
    for normalize in (errors.system_exit_code, cli_runtime.exit_code, shell_ui._exit_code):
        assert normalize(SystemExit(code)) == expected
        assert capsys.readouterr().err == output


class _Callback:
    def __init__(self, outcome):
        self.outcome = outcome

    def __call__(self, tokens, startup=True):
        if self.outcome == 'none':
            return None
        if self.outcome == 'value':
            return 7
        if self.outcome == 'keyboard':
            raise KeyboardInterrupt()
        if self.outcome == 'exit-zero':
            raise SystemExit(0)
        if self.outcome == 'exit-int':
            raise SystemExit(5)
        if self.outcome == 'exit-string':
            raise SystemExit('plain string error')
        if self.outcome == 'exit-exception':
            raise SystemExit(ValueError('private exception detail'))
        if self.outcome == 'command-error':
            raise errors.CommandError('safe command failure', exit_code=7)
        if self.outcome == 'usage-error':
            raise errors.UsageError('safe usage failure')
        if self.outcome == 'live-disabled':
            raise errors.LiveOperationDisabled('run.start')
        if self.outcome == 'runtime':
            raise RuntimeError('runtime secret detail')
        raise AssertionError(self.outcome)


@pytest.mark.parametrize('outcome, expected, expected_err, forbidden', [
    ('none', 0, '', ''),
    ('value', 7, '', ''),
    ('keyboard', 130, '', ''),
    ('exit-zero', 0, '', ''),
    ('exit-int', 5, '', ''),
    ('exit-string', 1, 'plain string error\n', ''),
    ('exit-exception', 1, 'ValueError\n', 'private exception detail'),
    ('command-error', 7, 'error: safe command failure\n', ''),
    ('usage-error', 2, 'usage_error: safe usage failure\n', ''),
    ('live-disabled', 1, 'live_operation_disabled: 该操作在离线重构边界中已禁用: run.start\n', ''),
    ('runtime', 1, '命令执行失败: RuntimeError\n', 'runtime secret detail'),
])
def test_run_session_argv_uses_shared_callback_boundary(outcome, expected, expected_err, forbidden, capsys):
    rc = shell_ui.run_session(
        argv=['cmd'], startup=False, execute=_Callback(outcome),
        banner_fn=lambda: None, context_fn=lambda: '> ',
    )
    captured = capsys.readouterr()
    assert rc == expected
    assert captured.err == expected_err
    if forbidden:
        assert forbidden not in captured.out + captured.err


@pytest.mark.parametrize('outcome, expected, expected_err, forbidden', [
    ('none', 0, '', ''),
    ('value', 7, '', ''),
    ('keyboard', 130, '', ''),
    ('exit-zero', 0, '', ''),
    ('exit-int', 5, '', ''),
    ('exit-string', 1, 'plain string error\n', ''),
    ('exit-exception', 1, 'ValueError\n', 'private exception detail'),
    ('command-error', 7, 'error: safe command failure\n', ''),
    ('usage-error', 2, 'usage_error: safe usage failure\n', ''),
    ('live-disabled', 1, 'live_operation_disabled: 该操作在离线重构边界中已禁用: run.start\n', ''),
    ('runtime', 1, '命令执行失败: RuntimeError\n', 'runtime secret detail'),
])
def test_run_session_interactive_uses_shared_callback_boundary(outcome, expected, expected_err, forbidden, monkeypatch, capsys):
    lines = iter(['cmd', 'exit'])

    def fake_input(prompt=''):
        try:
            return next(lines)
        except StopIteration:
            raise EOFError

    monkeypatch.setattr(builtins, 'input', fake_input)
    rc = shell_ui.run_session(
        argv=[], startup=False, execute=_Callback(outcome),
        banner_fn=lambda: None, context_fn=lambda: '> ',
    )
    captured = capsys.readouterr()
    assert rc == 0
    if expected:
        assert '命令返回码: %d' % expected in captured.err
    else:
        assert '命令返回码' not in captured.err
    assert expected_err in captured.err
    if forbidden:
        assert forbidden not in captured.out + captured.err
