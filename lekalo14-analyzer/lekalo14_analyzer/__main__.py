"""Run the analyzer from the terminal: `python -m lekalo14_analyzer ROOT [--language py]`."""
import argparse
import sys
from pathlib import Path

from .page import page_add


def main(argv=None):
    """Add the analyzer to the map of `ROOT`, writing the map first when there is none."""
    parser = argparse.ArgumentParser(prog='lekalo14-analyzer', description=__doc__)
    parser.add_argument('root', help='folder of the project')
    parser.add_argument('--language', default=None,
                        help='language to read: php, py, js, go, java, cs or rust; default: the most common code language')
    args = parser.parse_args(argv)
    page = Path(args.root) / '.lekalo14' / 'map.html'
    if not page.is_file():
        from lekalo14.cli import main as engine_main
        return engine_main(['map', '--html', str(args.root)])
    for line in page_add(page, Path(args.root), language=args.language):
        print(line)
    return 0


if __name__ == '__main__':
    sys.exit(main())
