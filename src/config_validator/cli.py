import argparse
import json
import sys
from dataclasses import asdict

from .core import ConfigurationError, load_config, validate_config


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Validate configuration against JSON Schema 2020-12.')
    parser.add_argument('config')
    parser.add_argument('--schema', required=True)
    parser.add_argument('--format', choices=('text', 'json'), default='text')
    parser.add_argument('--max-bytes', type=int, default=1048576)
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config, max_bytes=args.max_bytes)
        schema = load_config(args.schema, max_bytes=args.max_bytes)
        issues = validate_config(config, schema)
        if args.format == 'json':
            print(json.dumps({'valid': not issues, 'issues': [asdict(issue) for issue in issues]}, indent=2))
        elif issues:
            for issue in issues:
                path = json.dumps(issue.path, ensure_ascii=True)[1:-1] or '(root)'
                print(f'{path}: {issue.message}')
        else:
            print('Configuration is valid')
        return 1 if issues else 0
    except ConfigurationError as error:
        print(f'config-validator: {error}', file=sys.stderr)
        return 2
