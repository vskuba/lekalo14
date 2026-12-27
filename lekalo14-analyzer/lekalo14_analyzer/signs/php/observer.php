<?php
// Observer: a class keeps a list of objects or functions, a method puts a parameter into it, another loops over it
// and calls every kept one as a statement whose result nobody uses.
use PhpParser\Node;

class ObserverSign
{
    /** [owner, field, types, called method, enclosing method, file, line] */
    private array $calls = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        $names = $signs->importedNames($ast);
        $classes = array_filter($finder->findInstanceOf($ast, Node\Stmt\Class_::class),
            fn (Node\Stmt\Class_ $class) => isset($class->namespacedName));
        foreach ($classes as $class) {
            $name = $class->namespacedName->toString();
            $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
            $fields = $signs->fieldsOf($name);
            $lists = [];
            foreach ($fields as $field => [$base, $item, $coll]) {
                if ($coll || ($base !== null && $this->isObjectStorage($base))) {
                    $lists[$field] = [$base, $item];
                }
            }
            if (!$lists) {
                continue;
            }
            $methods = $class->getMethods();
            $paramTypes = [];
            foreach ($methods as $method) {
                $paramTypes[$method->name->toString()] = $signs->parameterTypes($method, $names, $space);
            }
            $puts = [];
            foreach ($methods as $method) {
                if (!$method->params) {
                    continue;
                }
                $methodName = $method->name->toString();
                $types = $paramTypes[$methodName];
                $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, $lists, $types, &$puts): void {
                    if ($node instanceof Node\Expr\Assign) {
                        $field = $this->ownField($node->var, $signs);
                        if ($field !== null && isset($lists[$field])) {
                            $value = $signs->variable($node->expr);
                            if ($value !== null && array_key_exists($value, $types)) {
                                $puts[$field][] = $types[$value];
                            }
                        }
                    } elseif ($node instanceof Node\Expr\MethodCall && $node->name instanceof Node\Identifier
                        && strtolower($node->name->toString()) === 'attach') {
                        $field = $this->ownField($node->var, $signs);
                        if ($field !== null && isset($lists[$field]) && $lists[$field][0] !== null
                            && $this->isObjectStorage($lists[$field][0])) {
                            $value = $signs->variable($node->args[0]->value ?? null);
                            if ($value !== null && array_key_exists($value, $types)) {
                                $puts[$field][] = $types[$value];
                            }
                        }
                    } elseif ($node instanceof Node\Expr\FuncCall && $node->name instanceof Node\Name
                        && strtolower($node->name->toString()) === 'array_push' && count($node->args) > 1) {
                        $field = $this->ownField($node->args[0]->value, $signs);
                        if ($field !== null && isset($lists[$field])) {
                            foreach (array_slice($node->args, 1) as $arg) {
                                $value = $signs->variable($arg->value);
                                if ($value !== null && array_key_exists($value, $types)) {
                                    $puts[$field][] = $types[$value];
                                }
                            }
                        }
                    }
                });
            }
            if (!$puts) {
                continue;
            }
            foreach ($methods as $method) {
                $copies = $this->fieldCopies($method, $signs);
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Foreach_::class) as $loop) {
                    $field = $this->loopField($loop->expr, $signs, $copies);
                    if ($field === null || !isset($puts[$field])) {
                        continue;
                    }
                    $part = $signs->variable($loop->valueVar);
                    if ($part === null) {
                        continue;
                    }
                    $found = $this->observerCall($loop->stmts, $part, $signs);
                    if ($found === null) {
                        continue;
                    }
                    $types = array_values(array_filter($puts[$field], fn (?string $one) => $one !== null && $one !== ''));
                    if ($lists[$field][1] !== null) {
                        $types[] = $lists[$field][1];
                    }
                    $this->calls[] = [$name, $field, array_values(array_unique($types)), $found['method'],
                        $method->name->toString(), $file, $found['line']];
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
        $groups = [];
        foreach ($this->calls as [$owner, $field, $types, $called, $enclosing, $file, $line]) {
            if (!isset($byName[$owner])) {
                continue;
            }
            if ($called !== null && $called === $enclosing) {
                continue; // a composite calls the same method on its parts
            }
            $chosen = null;
            foreach ($types as $type) {
                if (isset($byName[$type]) && (in_array($records[$byName[$type]]['kind'] ?? null, ['interface', 'abstract'], true)
                        || !empty($children[$type]))) {
                    $chosen = $type;
                    break;
                }
            }
            $parts = [$owner];
            if ($chosen !== null) {
                $parts = array_merge($parts, $this->below($chosen, $records, $byName, $children));
            }
            if (!isset($groups[$owner])) {
                $groups[$owner] = [$file, $line, $parts];
            } else {
                $groups[$owner][2] = array_merge($groups[$owner][2], $parts);
            }
        }
        foreach ($groups as $owner => [$file, $line, $parts]) {
            $parts = array_values(array_unique($parts));
            sort($parts);
            $records[$byName[$owner]]['groups'][] = ['kind' => 'observer', 'name' => strtr($owner, '\\', '.'),
                'file' => $file, 'line' => $line, 'parts' => $parts];
        }
    }

    /** The classes that implement a type of this project. */
    private function below(string $type, array $records, array $byName, array $children): array
    {
        $parts = [];
        for ($queue = [$type], $seen = [$type => true]; $queue;) {
            $name = array_pop($queue);
            foreach ($children[$name] ?? [] as $child) {
                if (isset($seen[$child])) {
                    continue;
                }
                $seen[$child] = true;
                $queue[] = $child;
                if (isset($byName[$child]) && ($records[$byName[$child]]['kind'] ?? null) === 'class') {
                    $parts[] = $child;
                }
            }
        }
        return $parts;
    }

    private function isObjectStorage(string $type): bool
    {
        $short = substr(strrchr('\\'.$type, '\\'), 1);
        return $short === 'SplObjectStorage';
    }

    /** The own field a property fetch or an element of it names. */
    private function ownField(Node $expr, PhpSigns $signs): ?string
    {
        while ($expr instanceof Node\Expr\ArrayDimFetch) {
            $expr = $expr->var;
        }
        return $signs->propertyIn($expr);
    }

    /** Variables of a method that hold a list field, name => field. */
    private function fieldCopies(Node\Stmt\ClassMethod $method, PhpSigns $signs): array
    {
        $copies = [];
        $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, &$copies): void {
            if ($node instanceof Node\Expr\Assign) {
                $name = $signs->variable($node->var);
                if ($name !== null) {
                    $field = $this->ownField($node->expr, $signs);
                    if ($field !== null) {
                        $copies[$name] = $field;
                    } else {
                        unset($copies[$name]);
                    }
                }
            }
        });
        return $copies;
    }

    private function loopField(Node $expr, PhpSigns $signs, array $copies): ?string
    {
        $field = $this->ownField($expr, $signs);
        if ($field !== null) {
            return $field;
        }
        $name = $signs->variable($expr);
        return $name !== null ? ($copies[$name] ?? null) : null;
    }

    /** The first direct call on the loop variable, when every call on it is a statement of its own. */
    private function observerCall(array $stmts, string $part, PhpSigns $signs): ?array
    {
        $direct = $calls = [];
        $stopped = false;
        $this->scanNodes($stmts, function (Node $node) use ($part, $signs, &$direct, &$calls, &$stopped): void {
            if ($node instanceof Node\Stmt\Return_ || $node instanceof Node\Stmt\Break_
                || $node instanceof Node\Stmt\Continue_) {
                $stopped = true;
            } elseif ($node instanceof Node\Stmt\Expression && $this->isPartCall($node->expr, $part, $signs)) {
                $direct[spl_object_id($node->expr)] = true;
            } elseif ($this->isPartCall($node, $part, $signs)) {
                $calls[] = $node;
            }
        });
        if ($stopped || !$calls) {
            return null;
        }
        foreach ($calls as $call) {
            if (!isset($direct[spl_object_id($call)])) {
                return null; // the answer is used, gathered, or decides the way
            }
        }
        $first = $calls[0];
        $method = null;
        if ($first instanceof Node\Expr\MethodCall || $first instanceof Node\Expr\NullsafeMethodCall) {
            $method = $first->name instanceof Node\Identifier ? $first->name->toString() : null;
        }
        return ['line' => $first->getStartLine(), 'method' => $method];
    }

    private function isPartCall(Node $node, string $part, PhpSigns $signs): bool
    {
        if ($node instanceof Node\Expr\MethodCall || $node instanceof Node\Expr\NullsafeMethodCall) {
            return $signs->variable($node->var) === $part;
        }
        if ($node instanceof Node\Expr\FuncCall) {
            return $signs->variable($node->name) === $part;
        }
        return false;
    }

    /** Walk nodes without entering functions or closures. */
    private function scanNodes($nodes, callable $visit): void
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
                    $this->scanNodes([$value], $visit);
                } elseif (is_array($value)) {
                    $this->scanNodes($value, $visit);
                }
            }
        }
    }
}

return new ObserverSign();
