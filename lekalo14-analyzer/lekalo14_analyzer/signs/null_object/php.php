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
        if ($expr instanceof Node\Expr\ConstFetch && in_array(strtolower($expr->name->toString()), ['null', 'false'], true)) {
            return true;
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
        return $expr instanceof Node\Expr\Variable && $expr->name === 'this';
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
                $abstract = $this->abstractMethodsOf($parent);
                if (!$abstract) {
                    continue; // the contract has no abstract method
                }
                if ($this->inheritsWork($one['parents'])) {
                    continue 2; // its parent works for it: one empty answer inside a working object
                }
                if ($this->isThrowable($one['parents'], $records, $byName)) {
                    continue 2; // an error object answers a hook, not an absent object
                }
                $writesAll = true;
                foreach ($abstract as $methodName) {
                    if (!isset($one['methods'][$methodName])) {
                        $writesAll = false; // it must write all abstract methods it inherits
                        break;
                    }
                }
                if (!$writesAll) {
                    continue;
                }
                if (!$this->siblingHasWork($parent, $name, $abstract, $children, $byName, $records)) {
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

    /** A parent and every ancestor of it, by name. */
    private function ancestors(string $parent): array
    {
        $found = [];
        for ($queue = [$parent], $seen = [$parent => true]; $queue;) {
            $name = array_pop($queue);
            foreach ($this->classes[$name]['parents'] ?? [] as $one) {
                if (!isset($seen[$one])) {
                    $seen[$one] = true;
                    $found[] = $one;
                    $queue[] = $one;
                }
            }
        }
        return $found;
    }

    /** Whether a parent or an ancestor has a ready method that does something. */
    private function inheritsWork(array $parents): bool
    {
        foreach ($parents as $parent) {
            foreach ([$parent, ...$this->ancestors($parent)] as $name) {
                foreach ($this->classes[$name]['methods'] ?? [] as $method) {
                    if (!$method['abstract'] && !$method['neutral']) {
                        return true;
                    }
                }
            }
        }
        return false;
    }

    /** Whether the class stands in the standard library's error tree. */
    private function isThrowable(array $parents, array $records, array $byName): bool
    {
        for ($queue = $parents, $seen = []; $queue;) {
            $name = ltrim(array_pop($queue), '\\');
            if (isset($seen[$name])) {
                continue;
            }
            $seen[$name] = true;
            if (class_exists($name, false) || interface_exists($name, false)) {
                if (is_a($name, \Throwable::class, true)) {
                    return true;
                }
                continue;
            }
            $one = $records[$byName[$name] ?? ''] ?? null;
            if ($one === null) {
                continue;
            }
            foreach ([...($one['ext'] ?? []), ...($one['impl'] ?? [])] as $parent) {
                $queue[] = $parent;
            }
        }
        return false;
    }

    /** The abstract methods a parent and its ancestors declare. */
    private function abstractMethodsOf(string $parent): array
    {
        $found = [];
        for ($queue = [$parent], $seen = [$parent => true]; $queue;) {
            $name = array_pop($queue);
            foreach ($this->classes[$name]['methods'] ?? [] as $methodName => $method) {
                if ($method['abstract']) {
                    $found[$methodName] = true;
                }
            }
            foreach ($this->classes[$name]['parents'] ?? [] as $one) {
                if (!isset($seen[$one])) {
                    $seen[$one] = true;
                    $queue[] = $one;
                }
            }
        }
        return array_keys($found);
    }

    /** A sibling writes one of the same abstract methods with work. */
    private function siblingHasWork(string $parent, string $candidate, array $abstract, array $children, array $byName,
        array $records): bool
    {
        $queue = [$parent];
        $seen = [$parent => true];
        foreach ($this->ancestors($parent) as $ancestor) {
            if (!isset($seen[$ancestor])) {
                $seen[$ancestor] = true;
                $queue[] = $ancestor;
            }
        }
        for (; $queue;) {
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
                foreach ($abstract as $methodName) {
                    $method = $this->classes[$child]['methods'][$methodName] ?? null;
                    if ($method !== null && !$method['neutral']) {
                        return true;
                    }
                }
            }
        }
        return false;
    }
}

return new NullObjectSign();
