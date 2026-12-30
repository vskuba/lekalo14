"""Proves Prototype when all classes are known, the same for the languages whose signs are written in Python."""
from ...sign_groups import add


def join_prototypes(copies, kept_calls, kept_clones, types):
    """Rows (class, method, file, line): a copy method proved by a call on a kept object of its type.

    kept_calls: (method, receiver type, file, line); kept_clones: (receiver type, file, line) for PHP `clone $kept`.
    """
    seen = set()
    for cls, method, rel, line in copies:
        if cls not in types.all or (cls, method) in seen:
            continue
        ok = False
        for call_method, receiver, crel, cline in kept_calls:
            if call_method == method and receiver and (receiver == cls or cls in types.above(receiver)):
                ok = True
                break
        if not ok:
            for receiver, crel, cline in kept_clones:
                if receiver and (receiver == cls or cls in types.above(receiver)):
                    ok = True
                    break
        if ok:
            seen.add((cls, method))
            add(types.all[cls], 'prototype', cls + '::' + method, rel, line, [cls])
