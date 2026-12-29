import json
import subprocess
import sys

import pytest

from config_validator.core import ConfigurationError, load_config, validate_config


def test_json_and_schema_errors(tmp_path):
    path = tmp_path / 'config.json'
    path.write_text('{"port": "wrong", "password": "private-value"}')
    schema = {'type': 'object', 'properties': {'port': {'type': 'integer'}}}
    errors = validate_config(load_config(path), schema)
    assert errors[0].path == '/port'
    assert 'wrong' not in errors[0].message
    assert 'private-value' not in errors[0].message


def test_yaml_and_env(tmp_path):
    yaml = tmp_path / 'config.yaml'
    yaml.write_text('port: 8000\nenabled: true\n')
    assert load_config(yaml) == {'port': 8000, 'enabled': True}
    env = tmp_path / '.env'
    env.write_text('PORT=8000\nSECRET="${PRIVATE}"\n')
    assert load_config(env) == {'PORT': '8000', 'SECRET': '${PRIVATE}'}


@pytest.mark.parametrize('name,content', [('broken.json', '{'), ('broken.yaml', 'x: [oops'), ('.env', 'EMPTY'), ('file.txt', 'x')])
def test_invalid_files(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content)
    with pytest.raises(ConfigurationError):
        load_config(path)


def test_yaml_unsafe_tags(tmp_path):
    path = tmp_path / 'x.yaml'
    path.write_text('!!python/object/apply:os.system [echo dangerous]')
    with pytest.raises(ConfigurationError):
        load_config(path)


def test_invalid_schema_and_remote_reference():
    with pytest.raises(ConfigurationError):
        validate_config({}, {'type': 'nonsense'})
    with pytest.raises(ConfigurationError):
        validate_config({}, {'$ref': 'https://example.com/schema.json'})


def test_local_ref():
    assert validate_config(2, {'$defs': {'n': {'type': 'integer'}}, '$ref': '#/$defs/n'}) == ()


def test_cli_valid_and_invalid(tmp_path):
    schema = tmp_path / 'schema.json'
    schema.write_text('{"type":"object","required":["port"]}')
    config = tmp_path / 'config.json'
    config.write_text('{}')
    result = subprocess.run([sys.executable, '-m', 'config_validator', str(config), '--schema', str(schema), '--format', 'json'], text=True, capture_output=True)
    assert result.returncode == 1
    assert json.loads(result.stdout)['valid'] is False
    config.write_text('{"port":8000}')
    result = subprocess.run([sys.executable, '-m', 'config_validator', str(config), '--schema', str(schema)], text=True, capture_output=True)
    assert result.returncode == 0
    assert 'valid' in result.stdout


def test_cli_error_and_max_size(tmp_path):
    path = tmp_path / 'x.json'
    path.write_text('{}')
    with pytest.raises(ConfigurationError):
        load_config(path, max_bytes=1)
    result = subprocess.run([sys.executable, '-m', 'config_validator', str(path), '--schema', '/missing'], text=True, capture_output=True)
    assert result.returncode == 2
    assert 'Traceback' not in result.stderr


@pytest.mark.parametrize('content', ['BROKEN="unterminated', 'A B=secret-value'])
def test_invalid_env_syntax_is_rejected(tmp_path, content):
    path = tmp_path / '.env'
    path.write_text(content)
    with pytest.raises(ConfigurationError):
        load_config(path)


@pytest.mark.parametrize('content', ['1: value', 'date: 2026-01-02', 'x: .nan', 'x: 1\nx: 2'])
def test_yaml_must_be_unambiguous_json(tmp_path, content):
    path = tmp_path / 'x.yaml'
    path.write_text(content)
    with pytest.raises(ConfigurationError):
        load_config(path)


def test_json_duplicate_keys_and_nonfinite(tmp_path):
    path = tmp_path / 'x.json'
    for content in ['{"x": 1, "x": 2}', '{"x": NaN}']:
        path.write_text(content)
        with pytest.raises(ConfigurationError):
            load_config(path)


def test_main_in_process(tmp_path, capsys):
    from config_validator.cli import main

    config = tmp_path / 'x.json'
    schema = tmp_path / 'schema.json'
    config.write_text('{}')
    schema.write_text('{"required":["port"]}')
    assert main([str(config), '--schema', str(schema)]) == 1
    assert 'required' in capsys.readouterr().out
    assert main([str(config), '--schema', str(schema), '--format', 'json']) == 1
    assert json.loads(capsys.readouterr().out)['valid'] is False
    schema.write_text('{}')
    assert main([str(config), '--schema', str(schema)]) == 0
    assert 'valid' in capsys.readouterr().out
    assert main([str(config), '--schema', '/missing']) == 2
    assert 'config-validator' in capsys.readouterr().err


def test_root_and_empty_property_paths_are_distinct():
    root = validate_config({}, {'type': 'string'})
    empty = validate_config({'': 2}, {'properties': {'': {'type': 'string'}}})
    assert root[0].path == ''
    assert empty[0].path == '/'


def test_yaml_nested_keys_and_env_duplicates(tmp_path):
    path = tmp_path / 'x.yaml'
    path.write_text('outer:\n  1: value\n')
    with pytest.raises(ConfigurationError):
        load_config(path)
    path = tmp_path / '.env'
    path.write_text('KEY=1\nKEY=2')
    with pytest.raises(ConfigurationError):
        load_config(path)


def test_text_output_escapes_control_characters(tmp_path, capsys):
    from config_validator.cli import main

    config = tmp_path / 'x.json'
    schema = tmp_path / 'schema.json'
    config.write_text(json.dumps({'\x1b]0;changed\x07': 1}))
    schema.write_text(json.dumps({'properties': {'\x1b]0;changed\x07': {'type': 'string'}}}))
    assert main([str(config), '--schema', str(schema)]) == 1
    assert '\x1b' not in capsys.readouterr().out


def test_json_overflowing_float_is_rejected(tmp_path):
    path = tmp_path / 'x.json'
    path.write_text('{"port": 1e999}')
    with pytest.raises(ConfigurationError):
        load_config(path)
