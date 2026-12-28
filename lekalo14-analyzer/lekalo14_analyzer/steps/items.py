"""Methods with their actions and source code."""
import argparse, json, os, re, sys


def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', required=True, help='folder the facts paths are relative to')
    ap.add_argument('--facts', required=True, help='facts written by the scanner')
    ap.add_argument('--out', required=True, help='items file to write')
    ap.add_argument('--provider-rule', '--provider', dest='provider', default='none',
                    help='php (processors/<provider>) or py (package folder under the root)')
    ap.add_argument('--exclude', default=None,
                    help='comma-separated file prefixes to skip, or empty for none')
    ap.add_argument('--hide-strings', action='store_true',
                    help='show no text of the code: tests hold passwords and addresses')
    return ap


def hidden(line):
    """The line without the texts in it; `${…}` of a template goes with its text."""
    line = re.sub(r'(["\'`])(?:\\.|(?!\1).)*\1', r'\1…\1', line)
    return re.sub(r'(["\'`])(?!…)[^"\'`]*$', r'\1…', line)


def main(argv=None):
    args = parser().parse_args(argv)
    from . import model
    model.load(facts=args.facts, root=args.root, provider_rule=args.provider,
               exclude=model.parse_exclude(args.exclude))
    root = args.root if args.root.endswith(os.sep) else args.root + os.sep
    cache = {}

    def src(f):
        if f not in cache:
            with open(root + f, encoding='utf-8', errors='replace') as fh:
                cache[f] = fh.read().split('\n')
        return cache[f]

    show = hidden if args.hide_strings else str
    I = []
    for c in model.D:
        for m, h in (c['hits'] or {}).items():
            a, b = c['span'][m]
            L = src(c['file'])
            I.append(dict(c=c['name'], s=c['name'].split('\\')[-1], m=m, f=c['file'], l=a,
                          prov=c['prov'], con=c['con'], rep=c['rep'],
                          code='\n'.join(L[a - 1:b]),
                          h=[[k, l, show(L[l - 1].strip())[:140]] for k, l in h]))
    with open(args.out, 'w', encoding='utf-8') as fh:
        json.dump(I, fh, ensure_ascii=False)
    print(len(I), sum(len(i['h']) for i in I), sum(len(i['code']) for i in I),
          max((len(i['code']) for i in I), default=0))
    return 0


if __name__ == '__main__':
    sys.exit(main())
