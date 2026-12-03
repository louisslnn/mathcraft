import argparse
import json
from pathlib import Path
from .diagnostic import analyze


def main():
    parser = argparse.ArgumentParser(description='Offline deterministic layout ablation; no inference or job submission')
    parser.add_argument('--evidence', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--node', default='node')
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.evidence, args.output, args.node), indent=2))
    except (OSError, ValueError, TypeError, RuntimeError, KeyError) as error:
        parser.exit(1, f'{type(error).__name__}: {error}\n')


if __name__ == '__main__':
    main()
