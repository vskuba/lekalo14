<?php
// Chain of Responsibility: a class does the work itself or passes the call to the next one; the next one is an object it
// holds, or comes with the call: handle($request, $next).
use PhpParser\Node;

class ChainOfResponsibilitySign
{
    /** class => [name, type it wraps or null, file, line, methods passed on] */
    private array $single = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classes() as $class) {
            $name = $class->namespacedName->toString();
            foreach ($class->getMethods() as $method) {
                $steps = $method->stmts ?? [];
                $own = $method->name->toString();
                foreach ($finder->findInstanceOf($steps, Node\Expr\MethodCall::class) as $call) {
                    if (!$call->name instanceof Node\Identifier || $call->name->toString() !== $own) {
                        continue;
                    }
                    foreach ($method->params as $param) {
                        // handle($request, $next): $next->handle($request), or $stack->next()->handle($request, $stack)
                        $next = $call->var instanceof Node\Expr\MethodCall && $call->var->name instanceof Node\Identifier && $call->var->name->toString() === 'next'
                            ? $call->var->var : $call->var;
                        $type = $param->type instanceof Node\NullableType ? $param->type->type : $param->type;
                        if ($type instanceof Node\Name && count($method->params) > 1 && $signs->variable($next) === $signs->variable($param->var)) {
                            if ($next !== $call->var || strtolower($param->var->name) === 'next') {
                                $this->single[$name] ??= [$name, null, $file, $call->getStartLine(), [$own]];
                            }
                        }
                    }
                }
                foreach ($finder->findInstanceOf($steps, Node\Expr\FuncCall::class) as $call) {
                    if ($signs->variable($call->name) === 'next' && array_filter($method->params, fn ($p) => $signs->variable($p->var) === 'next')) {
                        $this->single[$name] ??= [$name, null, $file, $call->getStartLine(), [$own]]; // handle($request, callable $next)
                    }
                }
            }
            foreach ($signs->wrapperForwards($class) as $type => $calls) {
                if (count(array_unique(array_column($calls, 3))) > 1) {
                    continue; // a node with two sides, not a wrapper
                }
                $ways = array_unique(array_column($calls, 1));
                sort($ways);
                if ((in_array('pass', $ways, true) ? 'pass' : $ways[0]) !== 'choose') {
                    continue;
                }
                $this->single[$name] ??= [$name, $type, $file, $calls[0][0]->getStartLine(), array_unique(array_column($calls, 2))];
            }
        }
    }

    /** One group for all links that pass the call on the same type; a link alone is a group too. */
    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $groups = [];
        foreach ($this->single as [$name, $type, $file, $line, $same]) {
            if (!isset($byName[$name])) {
                continue;
            }
            $above = $signs->above($records, $byName, $name);
            if ($type !== null && !in_array($type, $above, true)) {
                continue; // it only uses an object with a method of the same name
            }
            // a link passes on at least half of what the type can do; one shared name is a question to a parent in a tree
            $can = array_filter(array_keys($records[$byName[$type ?? ''] ?? -1]['methods'] ?? []), fn (string $one) => !str_starts_with($one, '__'));
            if ($same && 2 * count(array_intersect($same, $can)) < count($can)) {
                continue;
            }
            if ($type === null) {
                // the links share the method: a parent has it, or a parent from a library may have it
                $shared = array_values(array_filter($above, fn (string $one) => !isset($byName[$one]) || isset($records[$byName[$one]]['methods'][$same[0]])));
                $type = $shared[0] ?? null;
                if ($type === null) {
                    continue;
                }
            }
            $groups[$type][] = [$type, $name, $file, $line];
        }
        foreach ($groups as $all) {
            [$type, $name, $file, $line] = $all[0];
            $parts = array_column($all, 1);
            sort($parts);
            $records[$byName[$name]]['groups'][] = ['kind' => 'chain_of_responsibility', 'name' => strtr($type, '\\', '.'),
                'file' => $file, 'line' => $line, 'parts' => $parts];
        }
    }
}

return new ChainOfResponsibilitySign();
