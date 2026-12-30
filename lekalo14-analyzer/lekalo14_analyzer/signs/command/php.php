<?php
// Command: classes of one contract of this project with one run method, keeping their
// data from the constructor, and an invoker that keeps such objects in a list and
// runs them all in a loop, or takes them out one after another, or keeps one in a
// field set by a method other than the constructor while the run method takes no
// parameters and gives nothing back that the caller uses. One picked by a key or
// a name is no command.
use PhpParser\Node;

class CommandSign
{
    /** contract => ['abstract' => [method => line], 'params' => [method => param count]] */
    private array $contracts = [];
    /** class => ['parents' => [...], 'ctorParams' => int, 'methods' => [name => line], 'fields' => [field => [base, item, coll]]] */
    private array $classes = [];
    /** class => [method => item type of an `@return X[]` docblock] */
    private array $returnItems = [];
    /** class => ['puts' => [field => [method, paramType]], 'loops' => [...], 'shifts' => [...], 'directs' => [...]] */
    private array $keeps = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classLikes() as $class) {
            $name = $class->namespacedName->toString();
            $isContract = $class instanceof Node\Stmt\Interface_
                || ($class instanceof Node\Stmt\Class_ && $class->isAbstract());
            if ($isContract) {
                $abstract = [];
                $params = [];
                foreach ($class->getMethods() as $method) {
                    if ($method->isAbstract() || $method->stmts === null) {
                        $abstract[$method->name->toString()] = $method->getStartLine();
                        $params[$method->name->toString()] = count($method->getParams());
                    }
                }
                if ($abstract) {
                    $this->contracts[$name] = ['abstract' => $abstract, 'params' => $params];
                }
                continue;
            }
            if (!$class instanceof Node\Stmt\Class_) {
                continue;
            }
            $parents = [];
            foreach ($class->implements as $type) {
                $parents[] = ltrim($type->toString(), '\\');
            }
            if ($class->extends instanceof Node\Name) {
                $parents[] = ltrim($class->extends->toString(), '\\');
            }
            $ctorParams = 0;
            $methods = [];
            $returnItems = [];
            $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
            foreach ($class->getMethods() as $method) {
                $methodName = $method->name->toString();
                if ($methodName === '__construct') {
                    $ctorParams = count($method->getParams());
                    continue;
                }
                if ($method->stmts !== null) {
                    $methods[$methodName] = $method->getStartLine();
                }
                $item = $signs->typeInComment($method->getDocComment()?->getText() ?? '', '@return');
                if ($item !== null) {
                    $returnItems[$methodName] = $signs->fullName($item, $signs->names(), $space);
                }
            }
            $this->classes[$name] = ['parents' => $parents, 'ctorParams' => $ctorParams, 'methods' => $methods,
                'fields' => $signs->fieldsOf($name)];
            $this->returnItems[$name] = $returnItems;
            $this->keeps[$name] = $this->keeps($class, $signs, $finder);
        }
    }

    /** How a class keeps contract objects and calls the run method on them, per shape. */
    private function keeps(Node\Stmt\Class_ $class, PhpSigns $signs, \PhpParser\NodeFinder $finder): array
    {
        $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
        $keeps = ['puts' => [], 'loops' => [], 'shifts' => [], 'directs' => []];
        foreach ($class->getMethods() as $method) {
            if ($method->stmts === null) {
                continue;
            }
            $methodName = $method->name->toString();
            $types = $signs->methodParamTypes($method, $signs->names(), $space);
            $copies = $signs->copiesOfProperties($method);
            $refLocals = [];
            foreach ($finder->findInstanceOf($method->stmts, Node\Stmt\Expression::class) as $stmt) {
                if ($stmt->expr instanceof Node\Expr\AssignRef && $stmt->expr->var instanceof Node\Expr\Variable
                    && is_string($stmt->expr->var->name) && $stmt->expr->expr instanceof Node\Expr\PropertyFetch
                    && $stmt->expr->expr->var instanceof Node\Expr\Variable && $stmt->expr->expr->var->name === 'this') {
                    $refLocals[$stmt->expr->var->name] = true;
                }
            }
            $bare = [];
            foreach ($finder->findInstanceOf($method->stmts, Node\Stmt\Expression::class) as $stmt) {
                $bare[spl_object_id($stmt->expr)] = true;
            }
            foreach ($finder->findInstanceOf($method->stmts, Node\Expr\Assign::class) as $assign) {
                if (!$assign->expr instanceof Node\Expr\Variable || !is_string($assign->expr->name)) {
                    continue;
                }
                $type = $types[$assign->expr->name] ?? null;
                if ($type === null) {
                    continue;
                }
                $field = $signs->propertyIn($assign->var);
                if ($field === null && $assign->var instanceof Node\Expr\ArrayDimFetch) {
                    $field = $signs->propertyIn($assign->var->var)
                        ?? ($assign->var->var instanceof Node\Expr\Variable
                            ? ($copies[$assign->var->var->name] ?? null)
                            ?? (isset($refLocals[$assign->var->var->name]) ? '*' : null) : null);
                }
                if ($field !== null) {
                    $keeps['puts'][$field] = [$methodName, $type];
                }
            }
            foreach ($finder->findInstanceOf($method->stmts, Node\Expr\MethodCall::class) as $call) {
                if (!$call->name instanceof Node\Identifier) {
                    continue;
                }
                $field = $signs->propertyIn($call->var);
                if ($field !== null) {
                    $keeps['directs'][] = ['method' => $methodName, 'field' => $field,
                        'call' => $call->name->toString(), 'line' => $call->getStartLine(),
                        'used' => !isset($bare[spl_object_id($call)])];
                }
            }
            foreach ($finder->findInstanceOf($method->stmts, Node\Stmt\Foreach_::class) as $loop) {
                if (!$loop->valueVar instanceof Node\Expr\Variable || !is_string($loop->valueVar->name)) {
                    continue;
                }
                $shape = $this->loopShape($loop->expr, $signs, $copies);
                if ($shape === null) {
                    continue;
                }
                foreach ($finder->findInstanceOf($loop->stmts, Node\Expr\MethodCall::class) as $call) {
                    if ($call->name instanceof Node\Identifier && $call->var instanceof Node\Expr\Variable
                        && $call->var->name === $loop->valueVar->name) {
                        $keeps['loops'][] = ['method' => $methodName] + $shape
                            + ['call' => $call->name->toString(), 'line' => $call->getStartLine(),
                                'used' => !isset($bare[spl_object_id($call)])];
                    }
                }
            }
            foreach ($finder->findInstanceOf($method->stmts, Node\Stmt\While_::class) as $loop) {
                $shifted = $this->shiftedVar($loop->cond, $signs, $copies);
                if ($shifted === null) {
                    continue;
                }
                foreach ($finder->findInstanceOf($loop->stmts, Node\Expr\MethodCall::class) as $call) {
                    if ($call->name instanceof Node\Identifier && $call->var instanceof Node\Expr\Variable
                        && $call->var->name === $shifted) {
                        $keeps['shifts'][] = ['method' => $methodName, 'field' => $this->shiftedField($loop->cond, $signs, $copies),
                            'call' => $call->name->toString(), 'line' => $call->getStartLine(),
                            'used' => !isset($bare[spl_object_id($call)])];
                    }
                }
            }
            foreach ($finder->findInstanceOf($method->stmts, Node\Expr\Assign::class) as $assign) {
                if (!$assign->var instanceof Node\Expr\Variable || !is_string($assign->var->name)
                    || !$assign->expr instanceof Node\Expr\FuncCall
                    || !$assign->expr->name instanceof Node\Name
                    || !in_array(strtolower($assign->expr->name->getLast()), ['array_shift', 'array_pop'], true)) {
                    continue;
                }
                $field = $this->dimField($assign->expr->args[0]->value ?? null, $signs, $copies);
                if ($field === null) {
                    continue;
                }
                foreach ($finder->findInstanceOf($method->stmts, Node\Expr\MethodCall::class) as $call) {
                    if ($call->name instanceof Node\Identifier && $call->var instanceof Node\Expr\Variable
                        && $call->var->name === $assign->var->name && $call->getStartLine() > $assign->getStartLine()) {
                        $keeps['shifts'][] = ['method' => $methodName, 'field' => $field,
                            'call' => $call->name->toString(), 'line' => $call->getStartLine(),
                            'used' => !isset($bare[spl_object_id($call)])];
                    }
                }
            }
        }
        return $keeps;
    }

    /** What a loop runs over: a field, a local copy of a field, or a getter on a field. */
    private function loopShape(Node $expr, PhpSigns $signs, array $copies): ?array
    {
        $field = $signs->propertyIn($expr);
        if ($field !== null) {
            return ['kind' => 'field', 'field' => $field];
        }
        if ($expr instanceof Node\Expr\Variable && is_string($expr->name) && isset($copies[$expr->name])) {
            return ['kind' => 'field', 'field' => $copies[$expr->name]];
        }
        if ($expr instanceof Node\Expr\MethodCall && $expr->name instanceof Node\Identifier
            && ($receiver = $signs->propertyIn($expr->var)) !== null) {
            return ['kind' => 'getter', 'receiver' => $receiver, 'getter' => $expr->name->toString()];
        }
        return null;
    }

    /** The variable a while condition takes out of a list, or null. */
    private function shiftedVar(Node $cond, PhpSigns $signs, array $copies): ?string
    {
        if (!$cond instanceof Node\Expr\Assign || !$cond->var instanceof Node\Expr\Variable
            || !is_string($cond->var->name) || !$cond->expr instanceof Node\Expr\FuncCall
            || !$cond->expr->name instanceof Node\Name
            || !in_array(strtolower($cond->expr->name->getLast()), ['array_shift', 'array_pop'], true)) {
            return null;
        }
        return $this->dimField($cond->expr->args[0]->value ?? null, $signs, $copies) !== null ? $cond->var->name : null;
    }

    private function shiftedField(Node $cond, PhpSigns $signs, array $copies): ?string
    {
        if (!$cond instanceof Node\Expr\Assign || !$cond->expr instanceof Node\Expr\FuncCall) {
            return null;
        }
        return $this->dimField($cond->expr->args[0]->value ?? null, $signs, $copies);
    }

    private function dimField(?Node $expr, PhpSigns $signs, array $copies): ?string
    {
        $field = $expr !== null ? $signs->propertyIn($expr) : null;
        if ($field !== null) {
            return $field;
        }
        return $expr instanceof Node\Expr\Variable && is_string($expr->name) ? $copies[$expr->name] ?? null : null;
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $children = $signs->childrenOf($records);
        foreach ($this->contracts as $contract => $one) {
            if (!isset($byName[$contract]) || count($one['abstract']) !== 1) {
                continue; // one run method only
            }
            $run = array_key_first($one['abstract']);
            $impls = [];
            for ($queue = [$contract], $seen = [$contract => true]; $queue;) {
                $name = array_pop($queue);
                foreach ($children[$name] ?? [] as $child) {
                    if (isset($seen[$child])) {
                        continue;
                    }
                    $seen[$child] = true;
                    $queue[] = $child;
                    if (!isset($byName[$child]) || ($records[$byName[$child]]['kind'] ?? null) !== 'class'
                        || ($this->classes[$child]['ctorParams'] ?? 0) < 1
                        || !isset($this->classes[$child]['methods'][$run])) {
                        continue;
                    }
                    $impls[] = $child;
                }
            }
            if (count($impls) < 2) {
                continue;
            }
            $invokers = [];
            $line = PHP_INT_MAX;
            foreach ($this->keeps as $owner => $keep) {
                if ($owner === $contract || in_array($owner, $impls, true) || !isset($byName[$owner])
                    || ($records[$byName[$owner]]['kind'] ?? null) !== 'class') {
                    continue;
                }
                foreach ($this->classes[$owner]['fields'] ?? [] as $field => $types) {
                    if (!in_array($contract, [$types[0], $types[1]], true)) {
                        continue;
                    }
                    $put = $keep['puts'][$field] ?? null;
                    if ($put === null || $put[1] !== $contract) {
                        continue;
                    }
                    foreach ($keep['loops'] as $loop) {
                        if ($loop['kind'] === 'field' && $loop['field'] === $field && $loop['call'] === $run
                            && $loop['method'] !== $put[0] && !$loop['used']) {
                            $invokers[] = $owner;
                            $line = min($line, $loop['line']);
                        }
                    }
                    foreach ($keep['shifts'] as $shift) {
                        if ($shift['field'] === $field && $shift['call'] === $run && $shift['method'] !== $put[0]
                            && !$shift['used']) {
                            $invokers[] = $owner;
                            $line = min($line, $shift['line']);
                        }
                    }
                    foreach ($keep['directs'] as $direct) {
                        if ($direct['field'] === $field && $direct['call'] === $run && $direct['method'] !== $put[0]
                            && $direct['method'] !== '__construct' && $put[0] !== '__construct'
                            && ($one['params'][$run] ?? 1) === 0 && !$direct['used']) {
                            $invokers[] = $owner;
                            $line = min($line, $direct['line']);
                        }
                    }
                }
                foreach ($keep['loops'] as $loop) {
                    if ($loop['kind'] !== 'getter' || $loop['call'] !== $run || $loop['used']) {
                        continue;
                    }
                    $keeperTypes = $this->classes[$owner]['fields'][$loop['receiver']] ?? null;
                    $keeper = $keeperTypes[0] ?? $keeperTypes[1] ?? null;
                    if ($keeper === null || ($this->returnItems[$keeper][$loop['getter']] ?? null) !== $contract) {
                        continue;
                    }
                    foreach ($this->keeps[$keeper]['puts'] ?? [] as $put) {
                        if ($put[1] === $contract) {
                            $invokers[] = $owner;
                            $invokers[] = $keeper;
                            $line = min($line, $loop['line']);
                            break;
                        }
                    }
                }
            }
            $invokers = array_values(array_unique($invokers));
            if (!$invokers || $line === PHP_INT_MAX) {
                continue;
            }
            $records[$byName[$contract]]['groups'][] = [
                'kind' => 'command', 'name' => strtr($contract, '\\', '.'), 'file' => $records[$byName[$contract]]['file'],
                'line' => $line, 'parts' => [$contract, ...$impls, ...$invokers],
            ];
        }
    }
}

return new CommandSign();
