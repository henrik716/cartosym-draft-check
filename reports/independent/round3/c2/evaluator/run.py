"""Runs every case of cases.json and writes results.json.

uv run --no-project python evaluator/run.py
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from lexer import CssSyntaxError  # noqa: E402
from parser import parse_expression_text, parse_style_text  # noqa: E402
from tojson import to_json, style_json, selector_json  # noqa: E402
from evaluate import evaluate, Context, EvalError  # noqa: E402

ROOT = os.path.dirname(HERE)

# Default values (clause 7, "Default class member values"), written as CartoSym-JSON
DEFAULT_DOT = {'type': 'Dot', 'size': {'px': 10}, 'color': 'white'}
DEFAULT_MARKER = {'elements': [DEFAULT_DOT]}
DEFAULTS = {'marker': DEFAULT_MARKER}


class ResolveError(Exception):
    pass


def json_pointer(doc, ptr):
    if ptr in (None, ''):
        return doc
    cur = doc
    for raw in ptr.lstrip('/').split('/'):
        key = raw.replace('~1', '/').replace('~0', '~')
        if isinstance(cur, list):
            i = int(key)
            if not 0 <= i < len(cur):
                return None
            cur = cur[i]
        elif isinstance(cur, dict):
            if key not in cur:
                return None
            cur = cur[key]
        else:
            return None
    return cur


def eval_expression_case(case):
    ctx = Context(case.get('properties'), case.get('system'), case.get('definitions'), case.get('variables'))
    if 'cql2_json' in case:
        expr = case['cql2_json']
    else:
        expr = to_json(parse_expression_text(case['cql2_text']))
    return evaluate(expr, ctx)


def text_json(case):
    """The CartoSym-JSON this evaluator derives from cql2_text (for comparison with cql2_json)."""
    return to_json(parse_expression_text(case['cql2_text']))


# ------------------------------------------------------------- resolution of a style for one feature
def assign(state, path, value):
    """Apply one symbolizer property assignment (path from the lhValue) to the resolved symbolizer."""
    container = state
    for depth, key in enumerate(path[:-1]):
        nxt_key = path[depth + 1]
        if isinstance(container, dict):
            child = container.get(key)
            if child is None:
                # Unset or null: start from the default value of that property (/req/json/partial-update:
                # values not specified are those "set by earlier rules or by default values")
                if depth == 0 and key in DEFAULTS:
                    child = copy.deepcopy(DEFAULTS[key])
                else:
                    child = [] if isinstance(nxt_key, int) else {}
                container[key] = child
            container = child
        elif isinstance(container, list):
            if not isinstance(key, int):
                raise ResolveError('member %s of an array' % key)
            if key >= len(container):
                raise ResolveError('index %d is not an element of the array (length %d)' % (key, len(container)))
            container = container[key]
        else:
            raise ResolveError('cannot assign into %r' % (container,))
    last = path[-1]
    if isinstance(container, dict):
        if isinstance(last, int):
            raise ResolveError('index into an object')
        container[last] = copy.deepcopy(value)
    elif isinstance(container, list):
        if not isinstance(last, int):
            raise ResolveError('member %s of an array' % last)
        if last < len(container):
            container[last] = copy.deepcopy(value)
        elif last == len(container):
            container.append(copy.deepcopy(value))
        else:
            raise ResolveError('index %d is beyond the end of the array (length %d): it is neither an element '
                               'nor the next position' % (last, len(container)))
    else:
        raise ResolveError('cannot assign into %r' % (container,))


def apply_rules(rules, state, ctx):
    for rule in rules:
        sel = selector_json(rule['selectors'])
        if sel is not None:
            if evaluate(sel, ctx) is not True:
                continue
        for path, value in rule['assignments']:
            v = to_json(value, {'style': True, 'prop': path[-1] if isinstance(path[-1], str) else None})
            assign(state, path, v)
        apply_rules(rule['nested'], state, ctx)


def resolve_case(case):
    style = parse_style_text(case['style'])
    style_json(style)  # validity of the conversion
    ctx = Context(case.get('properties'), {'dataLayer.id': case['layer']},
                  {n: to_json(v, {'style': True}) for n, v in style['variables']})
    state = {}
    apply_rules(style['rules'], state, ctx)
    return json_pointer(state, case['at'])


def run_case(case):
    kind = case['kind']
    try:
        if kind == 'expression':
            return eval_expression_case(case)
        if kind == 'style':
            doc = style_json(parse_style_text(case['style']))
            return json_pointer(doc, case.get('at'))
        if kind == 'resolved':
            return resolve_case(case)
        return {'error': 'unknown case kind'}
    except CssSyntaxError as ex:
        return {'error': 'not valid CartoSym-CSS: %s' % ex}
    except EvalError as ex:
        return {'error': 'cannot be evaluated: %s' % ex}
    except ResolveError as ex:
        return {'error': 'cannot be resolved: %s' % ex}


def main():
    with open(os.path.join(ROOT, 'cases.json'), encoding='utf-8') as f:
        cases = json.load(f)
    results = {}
    for case in cases:
        results[case['id']] = run_case(case)
    with open(os.path.join(ROOT, 'results.json'), 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    # diagnostics: compare cql2_text with cql2_json where both exist
    if '--check' in sys.argv:
        for case in cases:
            if case['kind'] == 'expression' and 'cql2_json' in case:
                try:
                    tj = text_json(case)
                except Exception as ex:  # noqa
                    tj = 'ERROR %s' % ex
                if tj != case['cql2_json']:
                    print('TEXT/JSON DIFFER', case['id'], json.dumps(tj, ensure_ascii=False),
                          json.dumps(case['cql2_json'], ensure_ascii=False))
    for case in cases:
        print(case['id'], '=>', json.dumps(results[case['id']], ensure_ascii=False))


if __name__ == '__main__':
    main()
