<?php
// Visitor: a class hands itself over: $visitor->visitText($this).
use PhpParser\Node;

class VisitorSign
{
    /** class => [name, file, line] */
    private array $single = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classes() as $class) {
            $name = $class->namespacedName->toString();
            foreach ($class->getMethods() as $method) {
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                    if (!$call->name instanceof Node\Identifier) {
                        continue;
                    }
                    $visitor = $signs->variable($call->var);
                    $handed = $call->args[0] ?? null;
                    if ($visitor !== null && $handed instanceof Node\Arg && $signs->variable($handed->value) === 'this'
                        && preg_match('~^(visit|walk)[A-Z]~', $call->name->toString())
                        && array_filter($method->params, fn ($p) => $signs->variable($p->var) === $visitor)) {
                        $this->single[$name] ??= [$name, $file, $call->getStartLine()];
                    }
                }
            }
        }
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $rows = [];
        foreach ($this->single as [$name, $file, $line]) {
            if (!isset($byName[$name])) {
                continue;
            }
            $rows[] = [$name, $signs->above($records, $byName, $name)[0] ?? null, $file, $line];
        }
        $signs->joinOneClass($records, $rows, 'visitor');
    }
}

return new VisitorSign();
