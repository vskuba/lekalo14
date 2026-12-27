<?php
// Registry: a class keeps objects or functions in a map; one method puts a parameter under another parameter key,
// another method gives the kept one back by its parameter key.
use PhpParser\Node;

class RegistrySign
{
    /** [owner, file, line, proofs, imports] */
    private array $found = [];
    /** class => ['methods' => non-ctor methods, 'props' => properties] */
    private array $shapes = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        $names = $signs->names();
        $classes = $signs->classes();
        foreach ($classes as $class) {
            $name = $class->namespacedName->toString();
            $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
            $this->shapes[$name] = ['methods' => count(array_filter($class->getMethods(),
                    fn ($one) => !in_array($one->name->toString(), ['__construct', '__destruct'], true))),
                'props' => count($class->getProperties())];
            $maps = [];
            foreach ($signs->fieldsOf($name) as $field => [$base, $item, $coll]) {
                if ($coll) {
                    $maps[$field] = $item;
                }
            }
            if (!$maps) {
                continue;
            }
            $methods = $class->getMethods();
            $types = $calls = $writers = [];
            foreach ($methods as $method) {
                $methodName = $method->name->toString();
                $types[$methodName] = $signs->parameterTypes($method, $names, $space);
                $calls[$methodName] = [];
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                    if ($signs->variable($call->var) === 'this' && $call->name instanceof Node\Identifier) {
                        $calls[$methodName][$call->name->toString()] = true;
                    }
                }
                $assignments = array_merge(
                    $finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class),
                    $finder->findInstanceOf($method->stmts ?? [], Node\Expr\AssignOp::class),
                    $finder->findInstanceOf($method->stmts ?? [], Node\Expr\AssignRef::class));
                foreach ($assignments as $assignment) {
                    $field = $this->ownField($assignment->var, $signs);
                    if ($field !== null && isset($maps[$field])) {
                        $writers[$field][$methodName] = true;
                    }
                }
            }
            $puts = $proofs = [];
            foreach ($methods as $method) {
                $methodName = $method->name->toString();
                if (strtolower($methodName) === '__construct') {
                    continue; // filled by the constructor or outside only: nobody puts
                }
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
                    $field = $this->directMapField($assign->var, $signs);
                    if ($field === null || !isset($maps[$field])) {
                        continue;
                    }
                    $expr = $assign->expr;
                    $valueName = $signs->variable($expr);
                    $valueIsParam = $valueName !== null && array_key_exists($valueName, $types[$methodName]);
                    $made = $expr instanceof Node\Expr\New_ || $expr instanceof Node\Expr\FuncCall
                        || $expr instanceof Node\Expr\StaticCall || $expr instanceof Node\Expr\MethodCall;
                    if (!$valueIsParam && !$made) {
                        continue;
                    }
                    if ($assign->var->dim === null
                        || !$this->keyIsName($assign->var->dim, $valueName, $types[$methodName], $method, $signs)) {
                        continue;
                    }
                    $proof = null;
                    if ($valueIsParam) {
                        if ($this->objectOrFunction($types[$methodName][$valueName])) {
                            $proof = $this->proofName($types[$methodName][$valueName], $name);
                        } elseif ($this->touchesValue($method, $valueName, $signs)
                            || $this->instanceofType($method, $valueName, $signs) !== null) {
                            $proof = $this->instanceofType($method, $valueName, $signs)
                                ?? ($this->objectOrFunction($maps[$field]) ? $maps[$field] : null);
                        }
                    } elseif ($expr instanceof Node\Expr\New_ && $expr->class instanceof Node\Name) {
                        // a parameter wrapped in a new object is not the parameter the caller gave
                        if ($this->wrapsObjectParameter($expr, $types[$methodName], $signs)) {
                            continue;
                        }
                        // the parser already resolved the class name to its full name
                        $proof = ltrim($expr->class->toString(), '\\');
                    }
                    $proof ??= $this->objectOrFunction($maps[$field]) ? $maps[$field] : null;
                    if ($proof === null) {
                        continue;
                    }
                    $proof = $this->proofName($proof, $name);
                    if ($this->sameClass($proof, $name)) {
                        continue; // the tree keeps its own kind: children, not registered services
                    }
                    $puts[$field][] = $methodName;
                    $proofs[$field][] = $proof;
                }
            }
            if (!$puts) {
                continue;
            }
            foreach ($methods as $method) {
                $methodName = $method->name->toString();
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class) as $return) {
                    if (!$return->expr instanceof Node) {
                        continue;
                    }
                    foreach ($maps as $field => $item) {
                        if (!isset($puts[$field]) || isset($writers[$field][$methodName])) {
                            continue;
                        }
                        $keyName = $this->getterKey($return->expr, $field, $types[$methodName], $signs);
                        if ($keyName === null) {
                            continue;
                        }
                        $putMethods = array_diff($puts[$field], [$methodName]);
                        if (!$putMethods) {
                            continue;
                        }
                        if ($this->reachesWriter($methodName, $writers[$field] ?? [], $calls)) {
                            continue;
                        }
                        $this->found[$name] = [$file, $return->getStartLine(),
                            array_values(array_unique($proofs[$field])),
                            array_values(array_unique(array_map(
                                fn (string $one) => strtolower(ltrim($one, '\\')), array_values($names))))];
                        break 3;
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
        foreach ($this->found as $owner => [$file, $line, $proofs, $imports]) {
            if (!$this->realProof($proofs, $imports, $byName, $records)) {
                continue;
            }
            if (isset($byName[$owner])) {
                $records[$byName[$owner]]['groups'][] = ['kind' => 'registry', 'name' => strtr($owner, '\\', '.'),
                    'file' => $file, 'line' => $line, 'parts' => [$owner]];
            }
        }
    }

    /** The field of a write that goes straight into the map, not into a list inside it. */
    private function directMapField(Node $var, PhpSigns $signs): ?string
    {
        if (!$var instanceof Node\Expr\ArrayDimFetch || $var->var instanceof Node\Expr\ArrayDimFetch) {
            return null;
        }
        return $signs->propertyIn($var->var);
    }

    /** A key is a name: a string or untyped parameter, or something read from the kept thing. */
    private function keyIsName(Node $dim, ?string $valueName, array $types, Node\Stmt\ClassMethod $method,
        PhpSigns $signs): bool
    {
        if ($dim instanceof Node\Expr\Variable) {
            $name = $signs->variable($dim);
            if ($name !== null && array_key_exists($name, $types)) {
                return $this->stringOrUntyped($types[$name]);
            }
            if ($name !== null) {
                foreach ($signs->finder()->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
                    if ($signs->variable($assign->var) === $name
                        && $this->nameSource($assign->expr, $valueName, $types, $signs)) {
                        return true;
                    }
                }
            }
            return false;
        }
        return $this->nameSource($dim, $valueName, $types, $signs);
    }

    /** A name source: a string or untyped parameter, a read of the kept thing, or one plain conversion of those. */
    private function nameSource(Node $expr, ?string $valueName, array $types, PhpSigns $signs): bool
    {
        if ($expr instanceof Node\Expr\Variable) {
            $name = $signs->variable($expr);
            return $name !== null && array_key_exists($name, $types) && $this->stringOrUntyped($types[$name]);
        }
        if ($valueName !== null && (($expr instanceof Node\Expr\PropertyFetch || $expr instanceof Node\Expr\MethodCall)
            && $signs->variable($expr->var) === $valueName)) {
            return true;
        }
        if ($expr instanceof Node\Expr\Cast) {
            return $this->nameSource($expr->expr, $valueName, $types, $signs);
        }
        if ($expr instanceof Node\Expr\FuncCall && count($expr->args) === 1) {
            return $this->nameSource($expr->args[0]->value, $valueName, $types, $signs);
        }
        if ($expr instanceof Node\Expr\BinaryOp) {
            return $this->nameSource($expr->left, $valueName, $types, $signs)
                || $this->nameSource($expr->right, $valueName, $types, $signs);
        }
        return false;
    }

    private function stringOrUntyped(?string $type): bool
    {
        if ($type === null || $type === '') {
            return true;
        }
        return strtolower(substr(strrchr('\\'.$type, '\\'), 1)) === 'string';
    }

    /** Whether the putting method reads an attribute of or calls a method of the kept thing. */
    private function touchesValue(Node\Stmt\ClassMethod $method, string $valueName, PhpSigns $signs): bool
    {
        $finder = $signs->finder();
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\PropertyFetch::class) as $fetch) {
            if ($signs->variable($fetch->var) === $valueName) {
                return true;
            }
        }
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
            if ($signs->variable($call->var) === $valueName) {
                return true;
            }
        }
        return false;
    }

    /** The class named in an instanceof check of the kept thing, or null. */
    private function instanceofType(Node\Stmt\ClassMethod $method, string $valueName, PhpSigns $signs): ?string
    {
        foreach ($signs->finder()->findInstanceOf($method->stmts ?? [], Node\Expr\Instanceof_::class) as $one) {
            if ($signs->variable($one->expr) === $valueName && $one->class instanceof Node\Name) {
                return $one->class->toString();
            }
        }
        return null;
    }

    /** The own field an assignment writes, including a list inside it. */
    private function ownField(Node $expr, PhpSigns $signs): ?string
    {
        while ($expr instanceof Node\Expr\ArrayDimFetch) {
            $expr = $expr->var;
        }
        return $signs->propertyIn($expr);
    }

    private function getterKey(Node $expr, string $field, array $types, PhpSigns $signs): ?string
    {
        if ($expr instanceof Node\Expr\BinaryOp\Coalesce) {
            if (!$expr->right instanceof Node\Expr\ConstFetch
                || strtolower($expr->right->name->toString()) !== 'null') {
                return null;
            }
            $expr = $expr->left;
        }
        if (!$expr instanceof Node\Expr\ArrayDimFetch || $expr->var instanceof Node\Expr\ArrayDimFetch) {
            return null;
        }
        if ($signs->propertyIn($expr->var) !== $field) {
            return null;
        }
        $keyName = $signs->variable($expr->dim);
        return $keyName !== null && array_key_exists($keyName, $types) ? $keyName : null;
    }

    /** Whether the getter itself can reach a method that writes the map. */
    private function reachesWriter(string $method, array $writers, array $calls): bool
    {
        $queue = [$method];
        $seen = [$method => true];
        while ($queue) {
            $name = array_pop($queue);
            foreach ($calls[$name] ?? [] as $called => $_) {
                if (isset($writers[$called])) {
                    return true;
                }
                if (!isset($seen[$called])) {
                    $seen[$called] = true;
                    $queue[] = $called;
                }
            }
        }
        return false;
    }

    private function objectOrFunction(?string $type): bool
    {
        if ($type === null || $type === '') {
            return false;
        }
        $short = strtolower(substr(strrchr('\\'.$type, '\\'), 1));
        return !in_array($short, ['int', 'float', 'string', 'bool', 'array', 'iterable', 'mixed', 'null', 'void',
            'resource', 'false', 'true', 'list'], true);
    }

    /** self and static name the class that keeps the map. */
    private function proofName(string $type, string $owner): string
    {
        return in_array(strtolower($type), ['self', 'static'], true) ? $owner : $type;
    }

    /** Whether a new object takes one of the method's object parameters as its content. */
    private function wrapsObjectParameter(Node\Expr\New_ $new, array $types, PhpSigns $signs): bool
    {
        foreach ($signs->finder()->findInstanceOf($new, Node\Expr\Variable::class) as $var) {
            $name = $signs->variable($var);
            if ($name !== null && array_key_exists($name, $types) && $this->objectOrFunction($types[$name])) {
                return true;
            }
        }
        return false;
    }

    /** Whether a proof names the class that keeps the map. */
    private function sameClass(string $type, string $owner): bool
    {
        $proof = strtolower(ltrim($type, '\\'));
        $class = strtolower(ltrim($owner, '\\'));
        if ($proof === $class) {
            return true;
        }
        $short = substr(strrchr('\\'.$proof, '\\'), 1);
        return $short === substr(strrchr('\\'.$class, '\\'), 1);
    }

    /** A proof is a class of this project, an imported class or a function type, not a template name. */
    private function realProof(array $proofs, array $imports, array $byName, array $records): bool
    {
        foreach ($proofs as $type) {
            $low = strtolower(ltrim($type, '\\'));
            $short = strtolower(substr(strrchr('\\'.$type, '\\'), 1));
            if (in_array($short, ['callable', 'closure'], true)) {
                return true;
            }
            if (isset($byName[$type]) || isset($byName[ltrim($type, '\\')])) {
                // a kept class must have work of its own, not only hold values
                $index = $byName[$type] ?? $byName[ltrim($type, '\\')];
                if (($records[$index]['kind'] ?? null) === 'interface') {
                    return true;
                }
                $shape = $this->shapes[$type] ?? $this->shapes[ltrim($type, '\\')] ?? null;
                if ($shape !== null) {
                    // a class with work of its own, or a bare identity class; not one that only holds values
                    return $shape['methods'] > 0 || $shape['props'] === 0;
                }
                foreach (array_keys($records[$index]['methods'] ?? []) as $methodName) {
                    if (!in_array($methodName, ['__construct', '__destruct'], true)) {
                        return true;
                    }
                }
                continue;
            }
            if (in_array($low, $imports, true)) {
                return true;
            }
        }
        return false;
    }
}

return new RegistrySign();
