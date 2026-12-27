<?php
// Registry: a class keeps objects or functions in a map; one method puts a parameter under another parameter key,
// another method gives the kept one back by its parameter key.
use PhpParser\Node;

class RegistrySign
{
    /** [owner, file, line, proofs, imports] */
    private array $found = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        $names = $signs->names();
        $classes = $signs->classes();
        foreach ($classes as $class) {
            $name = $class->namespacedName->toString();
            $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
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
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
                    $field = $this->directMapField($assign->var, $signs);
                    if ($field === null || !isset($maps[$field])) {
                        continue;
                    }
                    $keyName = $signs->variable($assign->var->dim);
                    $valueName = $signs->variable($assign->expr);
                    if ($keyName === null || $valueName === null || $keyName === $valueName
                        || !array_key_exists($keyName, $types[$methodName])
                        || !array_key_exists($valueName, $types[$methodName])) {
                        continue;
                    }
                    if (!$this->objectOrFunction($types[$methodName][$valueName])
                        && !$this->objectOrFunction($maps[$field])) {
                        continue;
                    }
                    $puts[$field][] = $methodName;
                    if ($this->objectOrFunction($types[$methodName][$valueName])) {
                        $proofs[$field][] = $this->proofName($types[$methodName][$valueName], $name);
                    }
                    if ($this->objectOrFunction($maps[$field])) {
                        $proofs[$field][] = $this->proofName($maps[$field], $name);
                    }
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
            if (!$this->realProof($proofs, $imports, $byName)) {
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

    /** A proof is a class of this project, an imported class or a function type, not a template name. */
    private function realProof(array $proofs, array $imports, array $byName): bool
    {
        foreach ($proofs as $type) {
            $low = strtolower(ltrim($type, '\\'));
            $short = strtolower(substr(strrchr('\\'.$type, '\\'), 1));
            if (in_array($short, ['callable', 'closure'], true)) {
                return true;
            }
            if (isset($byName[$type]) || isset($byName[ltrim($type, '\\')])
                || in_array($low, $imports, true)) {
                return true;
            }
        }
        return false;
    }
}

return new RegistrySign();
