<?php
// Adapter: a class answers for an interface or abstract class of this project, keeps one foreign object
// (from the imports) and passes the work of the contract methods on to it.
use PhpParser\Node;

class AdapterSign
{
    /** interface or abstract class => ['kind', 'all' => methods, 'abstract' => methods] */
    private array $types = [];
    /** concrete class => facts */
    private array $classes = [];
    /** project parent => list of [adapter, file, line] */
    private array $adapters = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        $names = $signs->importedNames($ast);
        $imports = array_values(array_unique(array_map(
            fn (string $one) => strtolower(ltrim($one, '\\')), array_values($names))));
        $classLikes = array_filter($finder->findInstanceOf($ast, Node\Stmt\ClassLike::class),
            fn (Node\Stmt\ClassLike $class) => isset($class->namespacedName));
        foreach ($classLikes as $class) {
            $name = $class->namespacedName->toString();
            $kind = $class instanceof Node\Stmt\Interface_ ? 'interface'
                : ($class instanceof Node\Stmt\Trait_ ? 'trait'
                    : ($class instanceof Node\Stmt\Class_ && $class->isAbstract() ? 'abstract' : 'class'));
            $all = $abstract = [];
            foreach ($class->getMethods() as $method) {
                $methodName = $method->name->toString();
                if ($method->isStatic() || in_array($methodName, ['__construct', '__destruct'], true)) {
                    continue;
                }
                $all[$methodName] = true;
                if ($method->isAbstract()) {
                    $abstract[$methodName] = true;
                }
            }
            $this->types[$name] = ['kind' => $kind, 'all' => array_keys($all), 'abstract' => array_keys($abstract)];
            if ($kind !== 'class' || !($class instanceof Node\Stmt\Class_)) {
                continue;
            }
            $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
            $fields = $this->classifyFields($class, $signs, $name, $names, $space);
            $objectFields = [];
            foreach ($fields as $field => $one) {
                if ($one['kind'] === 'object') {
                    $objectFields[] = $field;
                }
            }
            $methods = [];
            foreach ($class->getMethods() as $method) {
                if ($method->isStatic() || in_array($method->name->toString(), ['__construct', '__destruct'], true)) {
                    continue;
                }
                $methods[$method->name->toString()] = ['used' => $this->usedCalls($method, $signs, $objectFields)];
            }
            $ext = $class->extends instanceof Node\Name ? [$class->extends->toString()] : [];
            $impl = [];
            foreach ($class->implements as $one) {
                $impl[] = $one->toString();
            }
            $this->classes[$name] = ['file' => $file, 'imports' => $imports, 'ext' => $ext, 'impl' => $impl,
                'fields' => $fields, 'methods' => $methods];
        }
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        foreach ($this->classes as $name => $fact) {
            if (!isset($byName[$name]) || ($records[$byName[$name]]['kind'] ?? null) !== 'class') {
                continue;
            }
            $objectFields = $unknown = [];
            foreach ($fact['fields'] as $field => $one) {
                if ($one['kind'] === 'object') {
                    $objectFields[] = $field;
                } elseif ($one['kind'] === 'unknown') {
                    $unknown[] = $field;
                }
            }
            if (count($objectFields) !== 1 || $unknown) {
                continue;
            }
            $adaptee = $objectFields[0];
            $kept = $fact['fields'][$adaptee];
            if ($kept['collection'] || $kept['type'] === null || isset($byName[$kept['type']])
                || $this->excludedType($kept['type'])
                || !in_array(strtolower(ltrim($kept['type'], '\\')), $fact['imports'], true)) {
                continue;
            }
            $parents = [];
            foreach ([...$fact['ext'], ...$fact['impl']] as $parent) {
                if (isset($byName[$parent]) && in_array($records[$byName[$parent]]['kind'] ?? null,
                        ['interface', 'abstract'], true)) {
                    $parents[$parent] = true;
                }
            }
            foreach (array_keys($parents) as $parent) {
                $contract = $this->contract($parent, $records, $byName);
                if (!$contract) {
                    continue;
                }
                $delegated = [];
                foreach ($contract as $method) {
                    $used = $fact['methods'][$method]['used'][$adaptee] ?? null;
                    if ($used !== null) {
                        $delegated[$method] = $used;
                    }
                }
                $needed = count($contract) === 1 ? 1 : 2;
                if (count($delegated) < $needed) {
                    continue;
                }
                $this->adapters[$parent][] = ['name' => $name, 'file' => $fact['file'],
                    'line' => min($delegated)];
            }
        }
        foreach ($this->adapters as $parent => $list) {
            $parts = array_values(array_unique(array_column($list, 'name')));
            sort($parts);
            $first = $list[0];
            if (!isset($byName[$first['name']])) {
                continue;
            }
            $records[$byName[$first['name']]]['groups'][] = ['kind' => 'adapter',
                'name' => strtr($parent, '\\', '.'), 'file' => $first['file'], 'line' => $first['line'],
                'parts' => $parts];
        }
    }

    /** The methods of a project interface or abstract class, including the ones of its parents. */
    private function contract(string $type, array $records, array $byName): array
    {
        $methods = [];
        for ($queue = [$type], $seen = [$type => true]; $queue;) {
            $name = array_pop($queue);
            $info = $this->types[$name] ?? null;
            if ($info !== null) {
                if ($info['kind'] === 'interface') {
                    $add = $info['all'];
                } elseif ($info['kind'] === 'abstract') {
                    $add = $info['abstract'] ?: $info['all'];
                } else {
                    $add = [];
                }
                foreach ($add as $method) {
                    $methods[$method] = true;
                }
            }
            if (isset($byName[$name])) {
                $one = $records[$byName[$name]];
                foreach ([...($one['ext'] ?? []), ...($one['impl'] ?? [])] as $parent) {
                    if (isset($byName[$parent]) && !isset($seen[$parent])) {
                        $seen[$parent] = true;
                        $queue[] = $parent;
                    }
                }
            }
        }
        return array_keys($methods);
    }

    /** The first used call on each kept object field in a method. */
    private function usedCalls(Node\Stmt\ClassMethod $method, PhpSigns $signs, array $fields): array
    {
        if (!$fields) {
            return [];
        }
        $fieldSet = array_flip($fields);
        $aliases = [];
        $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, $fieldSet, &$aliases): void {
            if ($node instanceof Node\Expr\Assign) {
                $var = $signs->variable($node->var);
                if ($var !== null) {
                    $field = $signs->propertyIn($node->expr);
                    if ($field !== null && isset($fieldSet[$field])) {
                        $aliases[$var] = $field;
                    } else {
                        unset($aliases[$var]);
                    }
                }
            }
        });
        $calls = $direct = [];
        $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, $fieldSet, $aliases, &$calls, &$direct): void {
            if ($node instanceof Node\Stmt\Expression) {
                $field = $this->callField($node->expr, $signs, $fieldSet, $aliases);
                if ($field !== null) {
                    $direct[spl_object_id($node->expr)] = true;
                }
            } elseif ($node instanceof Node\Expr\MethodCall || $node instanceof Node\Expr\NullsafeMethodCall) {
                $field = $this->callField($node, $signs, $fieldSet, $aliases);
                if ($field !== null) {
                    $calls[] = [$node, $field];
                }
            }
        });
        $used = [];
        foreach ($calls as [$call, $field]) {
            if (!isset($direct[spl_object_id($call)])) {
                $line = $call->getStartLine();
                if (!isset($used[$field]) || $line < $used[$field]) {
                    $used[$field] = $line;
                }
            }
        }
        return $used;
    }

    private function callField(Node $call, PhpSigns $signs, array $fieldSet, array $aliases): ?string
    {
        if ($call instanceof Node\Expr\MethodCall || $call instanceof Node\Expr\NullsafeMethodCall) {
            $var = $call->var;
            if ($var instanceof Node\Expr\PropertyFetch && $signs->variable($var->var) === 'this'
                && $var->name instanceof Node\Identifier && isset($fieldSet[$var->name->toString()])) {
                return $var->name->toString();
            }
            $name = $signs->variable($var);
            if ($name !== null && isset($aliases[$name])) {
                return $aliases[$name];
            }
        }
        return null;
    }

    /** Every field of a class as object, plain data or unknown. */
    private function classifyFields(Node\Stmt\Class_ $class, PhpSigns $signs, string $name, array $names, string $space): array
    {
        $info = $signs->fieldsOf($name);
        $props = [];
        foreach ($class->getProperties() as $property) {
            $props[$property->props[0]->name->toString()] = ['kind' => 'property', 'node' => $property];
        }
        $ctor = $class->getMethod('__construct');
        $ctorComment = $ctor?->getDocComment()?->getText() ?? '';
        foreach ($ctor->params ?? [] as $param) {
            if (!$param->flags) {
                continue;
            }
            $field = $signs->variable($param->var);
            if ($field !== null && !isset($props[$field])) {
                $props[$field] = ['kind' => 'param', 'node' => $param, 'comment' => $ctorComment];
            }
        }
        $fields = [];
        foreach (array_unique(array_merge(array_keys($info), array_keys($props))) as $field) {
            $found = isset($info[$field]) ? $this->fromInfo($info[$field]) : null;
            if (($found === null || $found['kind'] === 'unknown') && isset($props[$field])) {
                $decl = $this->fromDeclaration($props[$field], $signs, $names, $space);
                if ($decl !== null) {
                    $found = $decl;
                }
            }
            if ($found === null || $found['kind'] === 'unknown') {
                $writes = $this->fromWrites($class, $field, $signs, $name, $names, $space);
                if ($writes !== null) {
                    $found = $writes;
                }
            }
            $fields[$field] = $found ?? ['kind' => 'unknown', 'type' => null, 'collection' => false];
        }
        return $fields;
    }

    private function fromInfo(array $info): array
    {
        [$base, $item, $coll] = $info;
        if ($coll) {
            if ($item !== null && !$this->plainType($item)) {
                return ['kind' => 'object', 'type' => $item, 'collection' => true];
            }
            return ['kind' => 'plain', 'type' => $item, 'collection' => true];
        }
        if ($base !== null) {
            if ($this->plainType($base)) {
                return ['kind' => 'plain', 'type' => $base, 'collection' => false];
            }
            return ['kind' => 'object', 'type' => $base, 'collection' => $this->collectionType($base)];
        }
        return ['kind' => 'unknown', 'type' => null, 'collection' => false];
    }

    private function fromDeclaration(array $decl, PhpSigns $signs, array $names, string $space): ?array
    {
        $node = $decl['node'];
        if ($decl['kind'] === 'property') {
            $found = $this->typeKind($node->type, $signs, $names, $space);
            if ($found !== null && $found['kind'] !== 'unknown') {
                return $found;
            }
            $comment = $node->getDocComment()?->getText() ?? '';
            $direct = $signs->directTypeInComment($comment, '@var');
            if ($direct !== null) {
                $found = $this->typeKindString($direct, $signs, $names, $space);
                if ($found['kind'] !== 'unknown') {
                    return $found;
                }
            }
            $default = $node->props[0]->default;
            return $default instanceof Node ? $this->exprKind($default, $signs, $names, $space) : null;
        }
        $found = $this->typeKind($node->type, $signs, $names, $space);
        if ($found !== null && $found['kind'] !== 'unknown') {
            return $found;
        }
        $comment = $decl['comment'] ?? '';
        $name = $signs->variable($node->var) ?? '';
        $direct = $signs->directTypeInComment($comment, '@var')
            ?? $signs->directTypeInComment($comment, '@param', $name);
        if ($direct !== null) {
            $found = $this->typeKindString($direct, $signs, $names, $space);
            if ($found['kind'] !== 'unknown') {
                return $found;
            }
        }
        return $node->default instanceof Node ? $this->exprKind($node->default, $signs, $names, $space) : null;
    }

    private function fromWrites(Node\Stmt\Class_ $class, string $field, PhpSigns $signs, string $name,
        array $names, string $space): ?array
    {
        $kinds = [];
        foreach ($class->getMethods() as $method) {
            $types = $signs->parameterTypes($method, $names, $space);
            foreach ($signs->finder()->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
                if ($this->ownField($assign->var, $signs) !== $field) {
                    continue;
                }
                $one = $this->exprKind($assign->expr, $signs, $names, $space, $types);
                if ($one !== null) {
                    $kinds[] = $one;
                }
            }
        }
        if (!$kinds) {
            return null;
        }
        foreach ($kinds as $one) {
            if ($one['kind'] === 'object') {
                return $one;
            }
        }
        foreach ($kinds as $one) {
            if ($one['kind'] === 'unknown') {
                return $one;
            }
        }
        return $kinds[0];
    }

    private function exprKind(Node $expr, PhpSigns $signs, array $names, string $space, array $types = []): ?array
    {
        if ($expr instanceof Node\Expr\New_ && $expr->class instanceof Node\Name) {
            $raw = $expr->class->toString();
            return ['kind' => 'object', 'type' => $raw, 'collection' => $this->collectionType($raw)];
        }
        if ($expr instanceof Node\Scalar || $expr instanceof Node\Expr\Array_
            || ($expr instanceof Node\Expr\ConstFetch && in_array(strtolower($expr->name->toString()),
                ['true', 'false', 'null'], true))) {
            return ['kind' => 'plain', 'type' => null, 'collection' => false];
        }
        if ($expr instanceof Node\Expr\Variable) {
            $name = $signs->variable($expr);
            if ($name !== null && array_key_exists($name, $types)) {
                return $types[$name] === null ? ['kind' => 'unknown', 'type' => null, 'collection' => false]
                    : $this->typeKindString($types[$name], $signs, $names, $space);
            }
            return ['kind' => 'unknown', 'type' => null, 'collection' => false];
        }
        if ($expr instanceof Node\Expr\Clone_) {
            return ['kind' => 'unknown', 'type' => null, 'collection' => false];
        }
        return null;
    }

    private function typeKind(?Node $type, PhpSigns $signs, array $names, string $space): ?array
    {
        if ($type === null) {
            return null;
        }
        while ($type instanceof Node\NullableType) {
            $type = $type->type;
        }
        if ($type instanceof Node\UnionType) {
            $kinds = [];
            foreach ($type->types as $one) {
                $found = $this->typeKind($one, $signs, $names, $space);
                if ($found !== null) {
                    $kinds[] = $found;
                }
            }
            foreach ($kinds as $one) {
                if ($one['kind'] === 'object') {
                    return $one;
                }
            }
            return $kinds[0] ?? null;
        }
        if ($type instanceof Node\Name) {
            return $this->typeKindString($type->toString(), $signs, $names, $space);
        }
        if ($type instanceof Node\Identifier) {
            return $this->typeKindString($type->toString(), $signs, $names, $space);
        }
        return null;
    }

    private function typeKindString(string $type, PhpSigns $signs, array $names, string $space): array
    {
        $low = strtolower(ltrim($type, '\\'));
        if (in_array($low, ['mixed', 'object'], true)) {
            return ['kind' => 'unknown', 'type' => null, 'collection' => false];
        }
        if ($this->plainType($type)) {
            return ['kind' => 'plain', 'type' => $type, 'collection' => false];
        }
        if (in_array($low, ['callable', 'closure'], true)) {
            return ['kind' => 'object', 'type' => $type, 'collection' => false];
        }
        $full = str_contains($type, '\\') ? $type : $signs->fullName($type, $names, $space);
        return ['kind' => 'object', 'type' => ltrim($full, '\\'),
            'collection' => $this->collectionType($full)];
    }

    private function plainType(?string $type): bool
    {
        if ($type === null) {
            return false;
        }
        $short = strtolower(substr(strrchr('\\'.$type, '\\'), 1));
        return in_array($short, ['int', 'float', 'string', 'bool', 'array', 'iterable', 'null', 'void',
            'resource', 'false', 'true', 'list'], true);
    }

    private function collectionType(string $type): bool
    {
        $short = strtolower(substr(strrchr('\\'.$type, '\\'), 1));
        return str_contains($short, 'collection') || str_contains($short, 'iterator')
            || in_array($short, ['splobjectstorage', 'splfixedarray', 'arrayobject', 'traversable', 'generator'], true);
    }

    private function excludedType(string $type): bool
    {
        $short = strtolower(substr(strrchr('\\'.$type, '\\'), 1));
        return $this->collectionType($type) || str_contains($short, 'datetime') || str_contains($short, 'logger')
            || str_contains($short, 'container') || in_array($short, ['carbon', 'carbonimmutable', 'dateperiod',
                'dateinterval', 'carbonperiod'], true);
    }

    private function ownField(Node $expr, PhpSigns $signs): ?string
    {
        while ($expr instanceof Node\Expr\ArrayDimFetch) {
            $expr = $expr->var;
        }
        return $signs->propertyIn($expr);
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

return new AdapterSign();
