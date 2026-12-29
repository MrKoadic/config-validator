config-validator
================

Validate JSON, YAML and dotenv configuration files against JSON Schema Draft 2020-12 before starting a service or deploying a change.

Features
--------

- JSON, safe YAML and dotenv input.
- JSON Schema Draft 2020-12 validation, including local references.
- Stable JSON Pointer locations and rule names for validation failures.
- Text and JSON output with predictable exit statuses.
- File size limits and disabled remote schema retrieval.

Install
-------

Python 3.11 or newer is required. From a checkout:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
```

On Windows, activate the environment with `.venv\Scripts\activate`.

Usage
-----

```sh
config-validator examples/config.yaml --schema examples/schema.json
config-validator examples/config.yaml --schema examples/schema.json --format json
config-validator production.env --schema env.schema.json --max-bytes 2097152
```

The schema is a JSON or YAML file. For example, `examples/schema.json` requires a host and an integer port between 1 and 65535. A port with the wrong type yields a failure at `/port` with the `type` rule. The root location is an empty JSON Pointer string, displayed as `(root)` in text output. `/` identifies a property whose name is empty.

Dotenv values are always strings. `PORT=8000` must therefore be validated as a string, for example with `{"type":"string","pattern":"^[0-9]+$"}`. Empty values such as `KEY=` are accepted; bare keys without `=` are rejected. Environment interpolation is disabled, so `${SECRET}` remains literal text. The tool does not read or modify the process environment.

Output and exit codes
---------------------

JSON output contains `valid` and an `issues` array. Every issue has `path`, `message` and `rule` fields. Error messages deliberately omit configuration values and schema descriptions. Paths can still reveal configuration key names, so treat reports appropriately.

- `0`: configuration is valid.
- `1`: configuration does not satisfy the schema.
- `2`: usage, read, parse, schema or reference resolution error.

Validation is local. References inside the schema such as `#/$defs/port` work. HTTP URLs and other external references are not retrieved. `$schema` may identify Draft 2020-12 without triggering a network request. JSON Schema `format` annotations are not enforced; use explicit patterns or application validation when format checking is required.

Limits
------

Each input file defaults to a maximum of 1 MiB. `--max-bytes` changes that limit for both files. YAML uses a safe loader and must decode into JSON-compatible values. YAML timestamps, non-string mapping keys, non-finite numbers and custom object tags are rejected. Duplicate mapping keys are rejected in all three formats. This is a local development and CI tool, not a sandbox for untrusted schemas. Complex schemas, regular expressions or YAML aliases can consume substantial CPU or memory despite the file size limit.

Python API
----------

```python
from config_validator import load_config, validate_config

config = load_config("examples/config.yaml")
schema = load_config("examples/schema.json")
issues = validate_config(config, schema)

for issue in issues:
    print(issue.path, issue.rule)
```

`ConfigurationError` signals file, parse and schema resolution failures. Successful validation returns an empty tuple.

Development
-----------

```sh
python -m pip install -e '.[dev]'
python -m pytest
python -m ruff check .
python -m build
```

The tests cover all input formats, validation paths, unsafe YAML tags, remote references and CLI exit codes. The test command enforces at least 80% line coverage.

Community
---------

See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md). Licensed under the [MIT License](LICENSE).
