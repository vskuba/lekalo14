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
        $names = $signs->names();
        $imports = array_values(array_unique(array_map(
            fn (string $one) => strtolower(ltrim($one, '\\')), array_values($names))));
        $classLikes = $signs->classLikes();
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
                $methods[$method->name->toString()] = $this->methodFacts($method, $signs, $names, $space,
                    $objectFields);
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
                || $this->typeIsCollection($kept['type'], $records, $byName)
                || $this->excludedType($kept['type'], $records, $byName)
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
            if ($this->isOwnParent($kept['type'], $fact, $records, $byName)) {
                continue; // the kept object is of an interface or parent the class itself has
            }
            foreach (array_keys($parents) as $parent) {
                $contract = $this->contract($parent, $records, $byName);
                $written = array_values(array_intersect($contract, array_keys($fact['methods'])));
                if (!$written) {
                    continue;
                }
                $hands = [];
                foreach ($written as $method) {
                    $line = $this->handOverLine($fact['methods'][$method], $adaptee);
                    if ($line !== null) {
                        $hands[$method] = $line;
                    }
                }
                if (!$hands || 2 * count($hands) < count($written)) {
                    continue; // at least one, and more than half of the written contract hands over
                }
                $this->adapters[$parent][] = ['name' => $name, 'file' => $fact['file'],
                    'line' => min($hands)];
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

    /** A method's facts for the adapter check: parameters, kept-field calls and answers. */
    private function methodFacts(Node\Stmt\ClassMethod $method, PhpSigns $signs, array $names, string $space,
        array $fields): array
    {
        $params = array_keys($signs->parameterTypes($method, $names, $space));
        $paramSet = array_flip($params);
        $fact = ['params' => $params, 'calls' => [], 'returns' => [], 'locals' => [], 'assigns' => []];
        if (!$fields) {
            return $fact;
        }
        $fieldSet = array_flip($fields);
        $aliases = $locals = [];
        $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, $fieldSet, $paramSet, &$aliases, &$locals): void {
            if (!$node instanceof Node\Expr\Assign) {
                return;
            }
            $var = $signs->variable($node->var);
            if ($var === null) {
                return;
            }
            $field = $signs->propertyIn($node->expr);
            if ($field !== null && isset($fieldSet[$field])) {
                $aliases[$var] = $field;
            } else {
                unset($aliases[$var]);
            }
            $param = $this->paramOf($node->expr, $paramSet, $signs, $locals);
            if ($param !== null) {
                $locals[$var] = $param;
            } else {
                unset($locals[$var]);
            }
        });
        $fact['locals'] = $locals;
        $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, $fieldSet, $aliases, &$fact): void {
            if ($node instanceof Node\Stmt\Return_) {
                if ($node->expr !== null) {
                    $fact['returns'][] = $node;
                }
                return;
            }
            if ($node instanceof Node\Expr\Assign) {
                $var = $signs->variable($node->var);
                if ($var !== null) {
                    $fact['assigns'][$var] = $node->expr;
                }
                return;
            }
            if ($node instanceof Node\Expr\MethodCall || $node instanceof Node\Expr\NullsafeMethodCall) {
                if ($node->var instanceof Node\Expr\MethodCall || $node->var instanceof Node\Expr\NullsafeMethodCall) {
                    $fact['chained'][spl_object_id($node->var)] = true; // the answer is called further on
                }
                $field = $this->callField($node, $signs, $fieldSet, $aliases);
                if ($field !== null) {
                    $fact['calls'][] = ['field' => $field, 'line' => $node->getStartLine(), 'node' => $node];
                }
            }
        });
        return $fact;
    }

    /** The parameter a value comes from, through one plain conversion or local name, or null. */
    private function paramOf(Node $expr, array $paramSet, PhpSigns $signs, array $locals): ?string
    {
        if ($expr instanceof Node\Expr\Variable) {
            $name = $signs->variable($expr);
            if ($name !== null && isset($paramSet[$name])) {
                return $name;
            }
            return $name !== null ? ($locals[$name] ?? null) : null;
        }
        if ($expr instanceof Node\Expr\Cast) {
            return $this->paramOf($expr->expr, $paramSet, $signs, $locals);
        }
        if ($expr instanceof Node\Expr\FuncCall && count($expr->args) === 1) {
            return isset($expr->args[0]->value) ? $this->paramOf($expr->args[0]->value, $paramSet, $signs, $locals) : null;
        }
        if ($expr instanceof Node\Expr\Array_) {
            foreach ($expr->items as $item) {
                if ($item !== null && ($param = $this->paramOf($item->value, $paramSet, $signs, $locals)) !== null) {
                    return $param;
                }
            }
        }
        if ($expr instanceof Node\Expr\BinaryOp) {
            return $this->paramOf($expr->left, $paramSet, $signs, $locals)
                ?? $this->paramOf($expr->right, $paramSet, $signs, $locals);
        }
        return null;
    }

    /** The line of the first call on the kept field that hands the method's work over, or null. */
    private function handOverLine(array $fact, string $field): ?int
    {
        $paramSet = array_flip($fact['params']);
        foreach ($fact['calls'] as $call) {
            if ($call['field'] !== $field || isset($fact['chained'][spl_object_id($call['node'])])) {
                continue; // the answer goes on into another call, not back to the caller
            }
            if (!$fact['params']) {
                continue; // forwarding a call with no argument hands none of the method's parameters over
            }
            $passed = $this->callTakesParam($call['node'], $paramSet, $fact['locals']);
            if ($passed && $this->answerReturned($fact, $call['node'])) {
                return $call['line'];
            }
        }
        return null;
    }

    private function callTakesParam(Node\Expr\MethodCall|Node\Expr\NullsafeMethodCall $call, array $paramSet,
        array $locals): bool
    {
        foreach ($call->args as $arg) {
            if (isset($arg->value) && $this->valueTakesParam($arg->value, $paramSet, $locals)) {
                return true;
            }
        }
        return false;
    }

    /** Whether a value is a parameter, through one conversion, an array or a local name. */
    private function valueTakesParam(Node $expr, array $paramSet, array $locals): bool
    {
        if ($expr instanceof Node\Expr\Variable) {
            $name = $expr->name;
            return isset($paramSet[$name]) || isset($locals[$name]);
        }
        if ($expr instanceof Node\Expr\Cast) {
            return $this->valueTakesParam($expr->expr, $paramSet, $locals);
        }
        if ($expr instanceof Node\Expr\FuncCall && count($expr->args) === 1) {
            return isset($expr->args[0]->value) && $this->valueTakesParam($expr->args[0]->value, $paramSet, $locals);
        }
        if ($expr instanceof Node\Expr\Array_) {
            foreach ($expr->items as $item) {
                if ($item !== null && $this->valueTakesParam($item->value, $paramSet, $locals)) {
                    return true;
                }
            }
        }
        if ($expr instanceof Node\Expr\BinaryOp) {
            return $this->valueTakesParam($expr->left, $paramSet, $locals)
                || $this->valueTakesParam($expr->right, $paramSet, $locals);
        }
        return false;
    }

    /** Whether a call's answer is returned, also converted, or the method returns nothing. */
    private function answerReturned(array $fact, Node $call): bool
    {
        if (!$fact['returns']) {
            return true; // a void method gives nothing back
        }
        $finder = new \PhpParser\NodeFinder();
        foreach ($fact['returns'] as $return) {
            if ($return->expr === null) {
                continue;
            }
            foreach (array_merge($finder->findInstanceOf($return->expr, Node\Expr\MethodCall::class),
                $finder->findInstanceOf($return->expr, Node\Expr\NullsafeMethodCall::class)) as $one) {
                if ($one === $call) {
                    return true;
                }
            }
            if ($this->localAnswer($return->expr, $fact['assigns'], $call)) {
                return true;
            }
        }
        return false;
    }

    /** Whether a returned value is a local holding the call, also through one conversion. */
    private function localAnswer(Node $expr, array $assigns, Node $call): bool
    {
        if ($expr instanceof Node\Expr\Variable) {
            return ($assigns[$expr->name] ?? null) === $call;
        }
        if ($expr instanceof Node\Expr\Cast) {
            return $this->localAnswer($expr->expr, $assigns, $call);
        }
        if ($expr instanceof Node\Expr\FuncCall && count($expr->args) === 1) {
            return isset($expr->args[0]->value) && $this->localAnswer($expr->args[0]->value, $assigns, $call);
        }
        return false;
    }

    /** Whether the kept type is an interface or a parent the class itself has. */
    private function isOwnParent(string $type, array $fact, array $records, array $byName): bool
    {
        $want = strtolower(ltrim($type, '\\'));
        $queue = [...$fact['ext'], ...$fact['impl']];
        $seen = [];
        while ($queue) {
            $name = array_pop($queue);
            if (isset($seen[strtolower($name)])) {
                continue;
            }
            $seen[strtolower($name)] = true;
            if (strtolower(ltrim($name, '\\')) === $want) {
                return true;
            }
            if (isset($byName[$name])) {
                $queue = [...$queue, ...($records[$byName[$name]]['ext'] ?? []),
                    ...($records[$byName[$name]]['impl'] ?? [])];
            }
        }
        return false;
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
            return ['kind' => 'object', 'type' => $base, 'collection' => false];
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
            return ['kind' => 'object', 'type' => $raw, 'collection' => false];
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
        return ['kind' => 'object', 'type' => ltrim($full, '\\'), 'collection' => false];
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

    /** Standard interfaces and classes that are collections, by their full names or hierarchy. */
    private function typeIsCollection(string $type, array $records, array $byName): bool
    {
        $low = strtolower(ltrim($type, '\\'));
        if (in_array($low, ['traversable', 'iterator', 'iteratoraggregate', 'generator'], true)) {
            return true;
        }
        $parents = $this->ancestors($type, $records, $byName);
        foreach ($parents as $parent) {
            if (in_array(strtolower(ltrim($parent, '\\')),
                ['traversable', 'iterator', 'iteratoraggregate', 'generator'], true)) {
                return true;
            }
        }
        return $this->isLibraryInstance($type, \Traversable::class);
    }

    /** A value the class only carries: a date, an error, a collection, or a PSR service. */
    private function excludedType(string $type, array $records, array $byName): bool
    {
        $low = strtolower(ltrim($type, '\\'));
        if (in_array($low, ['throwable', 'exception', 'error', 'datetimeinterface', 'datetime',
            'datetimeimmutable', 'dateinterval', 'dateperiod', 'datetimezone',
            'psr\\log\\loggerinterface', 'psr\\container\\containerinterface'], true)) {
            return true;
        }
        foreach ($this->ancestors($type, $records, $byName) as $parent) {
            $name = strtolower(ltrim($parent, '\\'));
            if (in_array($name, ['throwable', 'exception', 'error', 'datetimeinterface',
                'psr\\log\\loggerinterface', 'psr\\container\\containerinterface'], true)) {
                return true;
            }
        }
        return $this->typeIsCollection($type, $records, $byName)
            || $this->isLibraryInstance($type, \Throwable::class)
            || $this->isLibraryInstance($type, \DateTimeInterface::class);
    }

    /** Parent type names of a project class or interface, as recorded by the scan. */
    private function ancestors(string $type, array $records, array $byName): array
    {
        $parents = [];
        for ($queue = [$type], $seen = []; $queue;) {
            $name = array_pop($queue);
            if (isset($seen[$name])) {
                continue;
            }
            $seen[$name] = true;
            if (!isset($byName[$name])) {
                continue;
            }
            $one = $records[$byName[$name]];
            foreach ([...($one['ext'] ?? []), ...($one['impl'] ?? [])] as $parent) {
                $parents[] = $parent;
                $queue[] = $parent;
            }
        }
        return $parents;
    }

    /** Whether an imported type is a standard library class that implements or extends a known type. */
    private function isLibraryInstance(string $type, string $known): bool
    {
        $raw = ltrim($type, '\\');
        $short = substr(strrchr('\\'.$raw, '\\'), 1);
        if (str_contains($raw, '\\') && class_exists($raw, false) && is_a($raw, $known, true)) {
            return true;
        }
        return class_exists($short, false) && is_a($short, $known, true);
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
