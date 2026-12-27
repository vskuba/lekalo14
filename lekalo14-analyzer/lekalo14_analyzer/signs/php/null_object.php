<?php
// Null object: a class of this project implementing an interface or parent that has
// real work elsewhere, where every method it writes does nothing: empty body,
// return;, return null;, or the neutral value of the declared type.
use PhpParser\Node;

class NullObjectSign
{
    /** class => ['parents' => [resolved names], 'methods' => [name => ['abstract' => bool, 'neutral' => bool, 'line' => int]]] */
    private array $classes = [];
    /** class => file */
    private array $files = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classLikes() as $class) {
            $name = $class->namespacedName->toString();
            $parents = [];
            if ($class instanceof Node\Stmt\Class_) {
                foreach ($class->implements as $type) {
                    $parents[] = ltrim($type->toString(), '\\');
                }
                if ($class->extends instanceof Node\Name) {
                    $parents[] = ltrim($class->extends->toString(), '\\');
                }
            } elseif ($class instanceof Node\Stmt\Interface_) {
                foreach ($class->extends as $type) {
                    $parents[] = ltrim($type->toString(), '\\');
                }
            }
            $methods = [];
            foreach ($class->getMethods() as $method) {
                $methodName = $method->name->toString();
                if (in_array($methodName, ['__construct', '__destruct', '__clone', '__sleep', '__wakeup'], true)) {
                    continue;
                }
                $methods[$methodName] = [
                    'abstract' => $method->isAbstract() || $method->stmts === null,
                    'neutral' => $this->neutral($method, $finder),
                    'returns' => ($method->stmts ?? []) !== [] && ($method->stmts[0] instanceof Node\Stmt\Return_)
                        && $method->stmts[0]->expr !== null,
                    'line' => $method->getStartLine(),
                ];
            }
            $this->classes[$name] = ['parents' => $parents, 'methods' => $methods];
            $this->files[$name] = $file;
        }
    }

    /** Whether a method does nothing: empty body, or one return of the neutral value. */
    private function neutral(Node\Stmt\ClassMethod $method, \PhpParser\NodeFinder $finder): bool
    {
        $stmts = $method->stmts ?? [];
        if ($stmts === []) {
            return true;
        }
        if ($finder->findInstanceOf($stmts, Node\Expr\Throw_::class)) {
            return false;
        }
        if (count($stmts) !== 1 || !$stmts[0] instanceof Node\Stmt\Return_) {
            return false;
        }
        $expr = $stmts[0]->expr;
        if ($expr === null) {
            return true;
        }
        if ($expr instanceof Node\Expr\ConstFetch && in_array(strtolower($expr->name->toString()), ['null', 'false', 'true'], true)) {
            return strtolower($expr->name->toString()) !== 'true';
        }
        if ($expr instanceof Node\Scalar\LNumber && $expr->value === 0) {
            return true;
        }
        if ($expr instanceof Node\Scalar\String_ && $expr->value === '') {
            return true;
        }
        if ($expr instanceof Node\Expr\Array_ && $expr->items === []) {
            return true;
        }
        if ($expr instanceof Node\Expr\Variable && $expr->name === 'this') {
            return true;
        }
        // handing the first argument straight back is no work of its own
        $params = $method->getParams();
        return $expr instanceof Node\Expr\Variable && $params && $params[0]->var instanceof Node\Expr\Variable
            && $expr->name === $params[0]->var->name;
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $children = $signs->childrenOf($records);
        foreach ($this->classes as $name => $one) {
            if (!isset($byName[$name]) || ($records[$byName[$name]]['kind'] ?? null) !== 'class' || !$one['methods']) {
                continue;
            }
            if (str_contains($this->files[$name], '/Tests/') || str_contains($this->files[$name], '/tests/')) {
                continue; // a test stub, not a null object
            }
            $hasNeutralReturn = false;
            foreach ($one['methods'] as $method) {
                if (!$method['neutral']) {
                    continue 2; // every method it writes must do nothing
                }
                if ($method['returns']) {
                    $hasNeutralReturn = true;
                }
            }
            if (!$hasNeutralReturn) {
                continue; // only empty bodies: a stub, not a null object
            }
            foreach ($one['parents'] as $parent) {
                if (!isset($byName[$parent]) || !in_array($records[$byName[$parent]]['kind'], ['interface', 'abstract'], true)) {
                    continue;
                }
                if (!$this->parentHasWork($parent) || !$this->otherImplHasWork($parent, $name, $children, $byName, $records)) {
                    continue;
                }
                $line = PHP_INT_MAX;
                foreach ($one['methods'] as $method) {
                    $line = min($line, $method['line']);
                }
                $records[$byName[$name]]['groups'][] = [
                    'kind' => 'null_object', 'name' => strtr($name, '\\', '.'), 'file' => $this->files[$name],
                    'line' => $line, 'parts' => [$parent, $name],
                ];
                break;
            }
        }
    }

    /** The parent declares an abstract method, or a method that does work there. */
    private function parentHasWork(string $parent): bool
    {
        foreach ($this->classes[$parent]['methods'] ?? [] as $method) {
            if ($method['abstract'] || !$method['neutral']) {
                return true;
            }
        }
        return false;
    }

    /** Another class of the family does real work in a method. */
    private function otherImplHasWork(string $parent, string $candidate, array $children, array $byName, array $records): bool
    {
        for ($queue = [$parent], $seen = [$parent => true]; $queue;) {
            $name = array_pop($queue);
            foreach ($children[$name] ?? [] as $child) {
                if (isset($seen[$child]) || $child === $candidate) {
                    continue;
                }
                $seen[$child] = true;
                $queue[] = $child;
                if (!isset($byName[$child]) || ($records[$byName[$child]]['kind'] ?? null) !== 'class') {
                    continue;
                }
                foreach ($this->classes[$child]['methods'] ?? [] as $method) {
                    if (!$method['neutral']) {
                        return true;
                    }
                }
            }
        }
        return false;
    }
}

return new NullObjectSign();
