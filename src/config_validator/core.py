import io
import json
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv.parser import parse_stream
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, _WrappedReferencingError
from referencing import Registry
from referencing.exceptions import NoSuchResource


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class Issue:
    path: str
    message: str
    rule: str


def _unique_mapping(pairs):
    entries = tuple(pairs)
    keys = tuple(key for key, _ in entries)
    if any(not isinstance(key, str) for key in keys) or len(set(keys)) != len(keys):
        raise ConfigurationError('Mapping keys must be unique strings')
    return dict(entries)


class _StrictSafeLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        return _unique_mapping((self.construct_object(key, deep=deep),
                                self.construct_object(value, deep=deep))
                               for key, value in node.value)


def _reject_constant(value):
    raise ConfigurationError('Non-finite numbers are not supported')


def load_config(path: str | Path, *, max_bytes: int = 1048576):
    source = Path(path)
    if max_bytes < 1:
        raise ConfigurationError('Size limit must be positive')
    try:
        with source.open('rb') as stream:
            raw = stream.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ConfigurationError('Configuration exceeds size limit')
        content = raw.decode('utf-8')
        if source.suffix.lower() == '.json':
            value = json.loads(content, object_pairs_hook=_unique_mapping,
                               parse_constant=_reject_constant)
            json.dumps(value, allow_nan=False)
            return value
        if source.suffix.lower() in {'.yaml', '.yml'}:
            value = yaml.load(content, Loader=_StrictSafeLoader)
            json.dumps(value, allow_nan=False)
            return value
        if source.name == '.env' or source.suffix.lower() == '.env':
            bindings = tuple(parse_stream(io.StringIO(content)))
            if any(binding.error or (binding.key is not None and binding.value is None)
                   for binding in bindings):
                raise ConfigurationError('Invalid dotenv syntax or key without a value')
            return _unique_mapping((binding.key, binding.value) for binding in bindings
                                   if binding.key is not None)
        raise ConfigurationError('Supported formats are .json, .yaml, .yml and .env')
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError, yaml.YAMLError) as error:
        if isinstance(error, ConfigurationError):
            raise
        raise ConfigurationError('Unable to read or parse configuration') from None


def _deny_remote(uri):
    raise NoSuchResource(ref=uri)


def validate_config(config, schema) -> tuple[Issue, ...]:
    try:
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, registry=Registry(retrieve=_deny_remote))
        errors = tuple(validator.iter_errors(config))
        return tuple(sorted((Issue(
            ''.join('/' + str(part).replace('~', '~0').replace('/', '~1')
                           for part in error.absolute_path),
            f'Validation failed for rule: {error.validator}',
            str(error.validator),
        ) for error in errors), key=lambda issue: (issue.path, issue.rule)))
    except SchemaError:
        raise ConfigurationError('Invalid JSON Schema') from None
    except (_WrappedReferencingError, ValueError, TypeError, RecursionError):
        raise ConfigurationError('Schema cannot be resolved; only local references are supported') from None
