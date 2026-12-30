import ast
from pathlib import Path


MODULES = ('cli_parser', 'cli_runtime', 'shell', 'shell_ui', 'shell_context')


def _literal_import_module_target(node):
    if not isinstance(node, ast.Call) or not node.args:
        return None
    func = node.func
    if isinstance(func, ast.Attribute):
        if func.attr != 'import_module':
            return None
    elif not (isinstance(func, ast.Name) and func.id == 'import_module'):
        return None
    arg = node.args[0]
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
        return arg.value
    return None


def _add_sportrun_dependency(deps, module_name):
    if module_name == 'sportrun':
        deps.add('sportrun')
    elif module_name.startswith('sportrun.'):
        deps.add(module_name[len('sportrun.'):].split('.')[0])


def _package_dependencies(name):
    path = Path(__file__).resolve().parents[1] / 'src' / 'sportrun' / (name + '.py')
    tree = ast.parse(path.read_text(encoding='utf-8'))
    deps = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level == 1:
                if node.module:
                    deps.add(node.module.split('.')[0])
                else:
                    deps.update(alias.name.split('.')[0] for alias in node.names)
            elif node.level == 0 and node.module:
                if node.module == 'sportrun':
                    deps.update(alias.name.split('.')[0] for alias in node.names)
                elif node.module.startswith('sportrun.'):
                    deps.add(node.module[len('sportrun.'):].split('.')[0])
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith('sportrun.'):
                    deps.add(alias.name[len('sportrun.'):].split('.')[0])
                elif alias.name == 'sportrun':
                    deps.add('sportrun')
        else:
            target = _literal_import_module_target(node)
            if target is not None:
                _add_sportrun_dependency(deps, target)
    return deps


def _local_dependencies(name):
    return _package_dependencies(name) & set(MODULES)


def _has_cycle(graph):
    visiting, done = set(), set()

    def visit(node):
        if node in visiting:
            return True
        if node in done:
            return False
        visiting.add(node)
        if any(visit(dep) for dep in graph.get(node, ())):
            return True
        visiting.remove(node)
        done.add(node)
        return False

    return any(visit(node) for node in graph)


def test_cli_runtime_shell_dependency_graph_is_acyclic():
    graph = {name: _local_dependencies(name) for name in MODULES}
    assert 'shell' not in graph['cli_runtime']
    assert not ({'shell', 'cli_runtime'} & graph['shell_ui'])
    assert not _has_cycle(graph)


def test_shell_ui_has_no_runtime_or_shell_imports_at_any_level():
    deps = _package_dependencies('shell_ui')
    assert not ({'shell', 'cli_runtime', 'cli', 'db', 'config', 'shell_context'} & deps)


def test_cli_parser_is_a_leaf_module_for_runtime_token_scanning():
    assert _package_dependencies('cli_parser') == set()
    assert 'cli_parser' in _package_dependencies('cli_runtime')


def test_dependency_scan_covers_literal_importlib_targets_without_shell_back_edge():
    deps = _package_dependencies('cli_runtime')
    assert 'shell' not in deps
    assert {'shell_ui', 'shell_context', 'cli_parser'} <= deps
    # The scanner must see literal importlib.import_module targets, not just
    # relative/absolute import statements.
    assert {'proxy_bridge', 'autoflow', 'db'} <= deps


def test_shell_context_has_no_runtime_or_shell_imports_at_any_level():
    deps = _package_dependencies('shell_context')
    assert not ({'shell', 'cli_runtime', 'cli', 'cli_parser', 'shell_ui'} & deps)
