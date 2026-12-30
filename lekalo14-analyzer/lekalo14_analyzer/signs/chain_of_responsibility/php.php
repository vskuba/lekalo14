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
                if (!$signs->oneWrapperSide($calls)) {
                    continue; // a node with two sides, not a wrapper
                }
                if ($signs->wrapperWay($calls) !== 'choose') {
                    continue;
                }
                $this->single[$name] ??= [$name, $type, $file, $calls[0][0]->getStartLine(), array_unique(array_column($calls, 2))];
            }
        }
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $resolve = function (array $records, array $byName, string $name, array $same) use ($signs): ?string {
            $above = $signs->above($records, $byName, $name);
            $shared = array_values(array_filter($above, fn (string $one) => !isset($byName[$one]) || isset($records[$byName[$one]]['methods'][$same[0]])));
            return $shared[0] ?? null;
        };
        $signs->joinOneClass($records, $this->single, 'chain_of_responsibility', $resolve);
    }
}

return new ChainOfResponsibilitySign();
