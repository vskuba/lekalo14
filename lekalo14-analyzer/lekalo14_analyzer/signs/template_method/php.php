<?php
// Template method: a concrete method of a parent calls on itself a method that is abstract in the parent,
// and at least two children of the project implement that step.
use PhpParser\Node;

class TemplateMethodSign
{
    /** class => ['abstract' => set, 'methods' => [name => ['abstract' => bool, 'body' => new|literal|other]]] */
    private array $classes = [];
    /** parent => [method => ['line' => int, 'step' => string]] */
    private array $templates = [];
    /** class::method => whether every answer is a new object */
    private array $newMethods = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        $classes = $signs->classes();
        foreach ($classes as $class) {
            $name = $class->namespacedName->toString();
            $abstract = [];
            $methods = [];
            foreach ($class->getMethods() as $method) {
                $methodName = $method->name->toString();
                if ($method->isAbstract()) {
                    $abstract[$methodName] = true;
                    $methods[$methodName] = ['abstract' => true, 'body' => 'abstract'];
                    continue;
                }
                $body = 'other';
                if (($method->stmts ?? []) === []) {
                    $body = 'empty';
                } elseif ($signs->onlyCreates($method) || $this->returnsNew($method, $class, $signs)) {
                    $body = 'new';
                } elseif ($this->singleStatic($method)) {
                    $body = 'factory';
                } elseif ($this->onlyLiteral($method)) {
                    $body = 'literal';
                } elseif ($this->onlyReads($method)) {
                    $body = 'read';
                }
                $methods[$methodName] = ['abstract' => false, 'body' => $body];
            }
            $this->classes[$name] = ['abstract' => $abstract, 'methods' => $methods];
            if (!$abstract) {
                continue;
            }
            foreach ($class->getMethods() as $method) {
                if ($method->isAbstract() || $method->isStatic()) {
                    continue;
                }
                $stmts = $method->stmts ?? [];
                if (count($stmts) === 1 && $stmts[0] instanceof Node\Stmt\Return_) {
                    continue; // returning the step's answer is delegation, not a skeleton
                }
                foreach ($finder->findInstanceOf($stmts, Node\Expr\MethodCall::class) as $call) {
                    if ($signs->variable($call->var) !== 'this' || !$call->name instanceof Node\Identifier) {
                        continue;
                    }
                    $step = $call->name->toString();
                    if (isset($abstract[$step])) {
                        $this->templates[$name][$method->name->toString()][] = ['line' => $call->getStartLine(),
                            'step' => $step];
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
        $children = $signs->childrenOf($records);
        foreach ($this->templates as $parent => $methods) {
            if (!isset($byName[$parent])) {
                continue;
            }
            // one find for a parent: the method calling the most abstract steps, then the first in the file
            $best = null;
            foreach ($methods as $method => $calls) {
                if ($best === null || count($calls) > count($best[1]) || (count($calls) === count($best[1])
                    && $calls[0]['line'] < $best[1][0]['line'])) {
                    $best = [$method, $calls];
                }
            }
            if ($best === null) {
                continue;
            }
            [$method, $calls] = $best;
            $steps = [];
            foreach ($calls as $call) {
                $steps[$call['step']] = true;
            }
            $parts = [];
            $working = 0;
            foreach (array_keys($steps) as $step) {
                $stepBodies = [];
                for ($queue = [$parent], $seen = [$parent => true]; $queue;) {
                    $name = array_pop($queue);
                    foreach ($children[$name] ?? [] as $child) {
                        if (isset($seen[$child])) {
                            continue;
                        }
                        $seen[$child] = true;
                        $queue[] = $child;
                        if (!isset($byName[$child]) || ($records[$byName[$child]]['kind'] ?? null) !== 'class') {
                            continue;
                        }
                        $body = $this->implementation($child, $parent, $step, $records, $byName);
                        if ($body !== null) {
                            $parts[$child] = true;
                            $stepBodies[] = $body;
                        }
                    }
                }
                if (count(array_filter($stepBodies, fn (string $body) => $body === 'other')) >= 2) {
                    $working++;
                }
            }
            if ($working === 0) {
                continue; // every step only reads, creates, or gives constants: no work in two children
            }
            $parts = array_values(array_keys($parts));
            if (count($parts) < 2) {
                continue;
            }
            $parts[] = $parent;
            $parts = array_values(array_unique($parts));
            sort($parts);
            $records[$byName[$parent]]['groups'][] = ['kind' => 'template_method',
                'name' => strtr($parent, '\\', '.').'::'.$method, 'file' => $records[$byName[$parent]]['file'],
                'line' => $calls[0]['line'], 'parts' => $parts];
        }
    }

    /** The body kind of the step as the concrete child implements it, or null when it does not. */
    private function implementation(string $child, string $parent, string $step, array $records, array $byName): ?string
    {
        for ($name = $child, $seen = []; isset($byName[$name]) && $name !== $parent && !isset($seen[$name]);) {
            $seen[$name] = true;
            $method = $this->classes[$name]['methods'][$step] ?? null;
            if ($method !== null && !$method['abstract']) {
                return $method['body'];
            }
            if ($method !== null && $method['abstract']) {
                return null;
            }
            $name = $records[$byName[$name]]['ext'][0] ?? '';
        }
        return null;
    }

    /** Every answer of the method is a new object, even when the body validates, loops or configures it first. */
    private function returnsNew(Node\Stmt\ClassMethod $method, Node\Stmt\ClassLike $class, PhpSigns $signs,
        array $seen = []): bool
    {
        $key = ($class->namespacedName?->toString() ?? '') . '::' . $method->name->toString();
        if (array_key_exists($key, $this->newMethods)) {
            return $this->newMethods[$key];
        }
        if (isset($seen[$key])) {
            return false;
        }
        $seen[$key] = true;
        $made = [];
        $returns = [];
        $this->walk($method->stmts ?? [], function (Node $node) use ($signs, $class, $seen, &$made, &$returns): void {
            if ($node instanceof Node\Expr\Assign) {
                $name = $signs->variable($node->var);
                if ($name !== null) {
                    $made[$name] = ($made[$name] ?? true)
                        && $this->isNewValue($node->expr, $class, $signs, $seen, $made);
                }
            } elseif ($node instanceof Node\Stmt\Return_) {
                $returns[] = $node;
            }
        });
        if (!$returns) {
            return $this->newMethods[$key] = false;
        }
        foreach ($returns as $return) {
            if ($return->expr === null || !$this->isNewValue($return->expr, $class, $signs, $seen, $made)) {
                return $this->newMethods[$key] = false;
            }
        }
        return $this->newMethods[$key] = true;
    }

    /** A value that is a new object, possibly through a helper method of the same class. */
    private function isNewValue(Node\Expr $expr, Node\Stmt\ClassLike $class, PhpSigns $signs,
        array $seen, array $made): bool
    {
        if ($expr instanceof Node\Expr\New_ || $expr instanceof Node\Expr\StaticCall) {
            return true;
        }
        if ($expr instanceof Node\Expr\MethodCall && $expr->name instanceof Node\Identifier
            && $signs->variable($expr->var) === 'this') {
            $name = $expr->name->toString();
            foreach ($class->getMethods() as $method) {
                if ($method->name->toString() === $name) {
                    return $this->returnsNew($method, $class, $signs, $seen);
                }
            }
            return false;
        }
        $name = $signs->variable($expr);
        return $name !== null && ($made[$name] ?? false);
    }

    /** Walk nodes without entering closures, functions or nested classes. */
    private function walk($nodes, callable $visit): void
    {
        foreach ((array) $nodes as $node) {
            if (!$node instanceof Node) {
                continue;
            }
            if ($node instanceof Node\Expr\Closure || $node instanceof Node\Expr\ArrowFunction
                || $node instanceof Node\Stmt\Function_ || $node instanceof Node\Stmt\ClassLike) {
                continue;
            }
            $visit($node);
            foreach ($node->getSubNodeNames() as $name) {
                $value = $node->$name;
                if ($value instanceof Node) {
                    $this->walk([$value], $visit);
                } elseif (is_array($value)) {
                    $this->walk($value, $visit);
                }
            }
        }
    }

    /** A body of one return of a static factory call. */
    private function singleStatic(Node\Stmt\ClassMethod $method): bool
    {
        $stmts = $method->stmts ?? [];
        return count($stmts) === 1 && $stmts[0] instanceof Node\Stmt\Return_
            && $stmts[0]->expr instanceof Node\Expr\StaticCall;
    }

    /** A body of one return of a literal or a class constant. */
    private function onlyLiteral(Node\Stmt\ClassMethod $method): bool
    {
        $stmts = $method->stmts ?? [];
        return count($stmts) === 1 && $stmts[0] instanceof Node\Stmt\Return_
            && $stmts[0]->expr instanceof Node && $this->literal($stmts[0]->expr);
    }

    private function literal(Node $expr): bool
    {
        if ($expr instanceof Node\Scalar\String_ || $expr instanceof Node\Scalar\LNumber
            || $expr instanceof Node\Scalar\DNumber) {
            return true;
        }
        if ($expr instanceof Node\Expr\ConstFetch) {
            return in_array(strtolower($expr->name->toString()), ['true', 'false', 'null'], true);
        }
        if ($expr instanceof Node\Expr\ClassConstFetch) {
            return true;
        }
        if ($expr instanceof Node\Expr\Array_) {
            foreach ($expr->items as $item) {
                if ($item === null || $item->unpack || !$this->literal($item->value)) {
                    return false;
                }
            }
            return true;
        }
        return false;
    }

    /** A body of one return that only reads fields, constants and values put together from them. */
    private function onlyReads(Node\Stmt\ClassMethod $method): bool
    {
        $stmts = $method->stmts ?? [];
        return count($stmts) === 1 && $stmts[0] instanceof Node\Stmt\Return_
            && $stmts[0]->expr !== null && $this->readValue($stmts[0]->expr);
    }

    private function readValue(Node $expr): bool
    {
        if ($expr instanceof Node\Scalar || $expr instanceof Node\Expr\ConstFetch
            || $expr instanceof Node\Expr\ClassConstFetch) {
            return true;
        }
        if ($expr instanceof Node\Expr\PropertyFetch || $expr instanceof Node\Expr\NullsafePropertyFetch
            || $expr instanceof Node\Expr\StaticPropertyFetch) {
            $var = $expr->var ?? ($expr->class ?? null);
            if ($var instanceof Node\Expr\Variable && $var->name === 'this') {
                return true;
            }
            return $var instanceof Node ? $this->readValue($var) : false;
        }
        if ($expr instanceof Node\Expr\ArrayDimFetch) {
            return $this->readValue($expr->var) && ($expr->dim === null || $this->readValue($expr->dim));
        }
        if ($expr instanceof Node\Expr\Array_) {
            foreach ($expr->items as $item) {
                if ($item === null || $item->unpack || !$this->readValue($item->value)
                    || ($item->key !== null && !$this->readValue($item->key))) {
                    return false;
                }
            }
            return true;
        }
        if ($expr instanceof Node\Expr\BinaryOp) {
            return $this->readValue($expr->left) && $this->readValue($expr->right);
        }
        if ($expr instanceof Node\Expr\Cast) {
            return $this->readValue($expr->expr);
        }
        if ($expr instanceof Node\Expr\BooleanNot || $expr instanceof Node\Expr\UnaryMinus
            || $expr instanceof Node\Expr\UnaryPlus) {
            return $this->readValue($expr->expr);
        }
        if ($expr instanceof Node\Expr\Ternary) {
            return $this->readValue($expr->cond) && ($expr->if === null || $this->readValue($expr->if))
                && $this->readValue($expr->else);
        }
        return false; // a variable, call, new object or assignment is work
    }
}

return new TemplateMethodSign();
