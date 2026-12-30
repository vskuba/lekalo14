<?php
// State: a context calls its state field, and another class of that family puts another state into the field.
use PhpParser\Node;

class StateSign
{
    /** calls on a state field: [context, family, field, file, line] */
    private array $stateCalls = [];
    /** writes into a field: [class, target, field, assigned class, file, line, method] */
    private array $stateWrites = [];
    /** class => [method => field it sets from a parameter] */
    private array $setters = [];
    /** calls that set a state: [writer, target, method, assigned class, file, line, caller] */
    private array $setterCalls = [];
    /** class => [method => [calling method => true]] */
    private array $callers = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        if (preg_match('~(^|/)(tests?|Tests?)(/|$)~', $file)) {
            return;
        }
        $finder = $signs->finder();
        $names = $signs->names();
        foreach ($signs->classes() as $class) {
            $name = $class->namespacedName->toString();
            $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
            $fields = $signs->fieldsOf($name);
            foreach ($class->getMethods() as $method) {
                $methodName = $method->name->toString();
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                    if ($call->name instanceof Node\Identifier && $signs->variable($call->var) === 'this') {
                        $this->callers[$name][$call->name->toString()][$methodName] = true;
                    }
                }
            }
            foreach ($class->getMethods() as $method) {
                $methodName = $method->name->toString();
                $local = $signs->methodParamTypes($method, $names, $space);
                $params = [];
                foreach ($method->params as $param) {
                    $paramName = $signs->variable($param->var);
                    if ($paramName !== null) {
                        $params[$paramName] = true;
                    }
                }
                if ($methodName !== '__construct') {
                    foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
                        $prop = $signs->propertyIn($assign->var);
                        $value = $signs->variable($assign->expr);
                        if ($prop !== null && $value !== null && isset($params[$value])) {
                            $this->setters[$name][$methodName] = $prop;
                        }
                    }
                }
                $isCreate = $methodName === '__construct';
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                    if (!$call->name instanceof Node\Identifier) {
                        continue;
                    }
                    $called = $call->name->toString();
                    $prop = $signs->propertyIn($call->var);
                    if (!$isCreate && $prop !== null && isset($fields[$prop]) && $fields[$prop][0] && !$fields[$prop][2]) {
                        $this->stateCalls[] = [$name, $fields[$prop][0], $prop, $file, $call->getStartLine()];
                    }
                    if (!$isCreate) {
                        $target = $this->receiverType($signs, $call->var, $name, $method, $names, $fields, $local, $space);
                        foreach ($call->args as $arg) {
                            if (!isset($arg->value)) {
                                continue;
                            }
                            $argType = $signs->valueType($arg->value, $name, $method, $names, $fields, $local, $space)[0];
                            if ($argType !== null) {
                                $this->setterCalls[] = [$name, $target, $called, $argType, $file, $call->getStartLine(), $methodName];
                            }
                        }
                    }
                }
                if ($methodName !== '__construct') {
                    foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
                        $prop = $signs->propertyIn($assign->var);
                        if ($prop !== null) {
                            $type = $signs->valueType($assign->expr, $name, $method, $names, $fields, $local, $space)[0];
                            if ($type !== null) {
                                $this->stateWrites[] = [$name, $name, $prop, $type, $file, $assign->getStartLine(), $methodName];
                            }
                        } elseif ($assign->var instanceof Node\Expr\PropertyFetch && $assign->var->name instanceof Node\Identifier) {
                            $target = $this->receiverType($signs, $assign->var->var, $name, $method, $names, $fields, $local, $space);
                            $type = $signs->valueType($assign->expr, $name, $method, $names, $fields, $local, $space)[0];
                            if ($type !== null) {
                                $this->stateWrites[] = [$name, $target, $assign->var->name->toString(), $type, $file,
                                    $assign->getStartLine(), $methodName];
                            }
                        }
                    }
                }
            }
        }
    }

    /** The class of an expression a method is called on: self, a field or a parameter. */
    private function receiverType(PhpSigns $signs, Node $expr, string $class, ?Node\Stmt\ClassMethod $method,
        array $names, array $fields, array $local, string $space): ?string
    {
        return $signs->valueType($expr, $class, $method, $names, $fields, $local, $space)[0];
    }

    /** A context calls its state field, and another class of that family changes the field. */
    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $children = $signs->childrenOf($records);
        $below = function (string $family, string $owner) use ($records, $byName, $children): array {
            $parts = [];
            for ($queue = [$family], $seen = [$family => true]; $queue;) {
                $name = array_pop($queue);
                foreach ($children[$name] ?? [] as $child) {
                    if (!isset($seen[$child])) {
                        $seen[$child] = true;
                        $queue[] = $child;
                        if (isset($byName[$child]) && ($records[$byName[$child]]['kind'] ?? null) === 'class' && $child !== $owner) {
                            $parts[] = $child;
                        }
                    }
                }
            }
            sort($parts);
            return $parts;
        };
        $groups = [];
        foreach ($this->stateCalls as [$context, $family, $field, $file, $line]) {
            if (!isset($byName[$context], $byName[$family])) {
                continue;
            }
            foreach (array_merge([$family], $signs->above($records, $byName, $family)) as $candidate) {
                if (!isset($byName[$candidate])) {
                    continue;
                }
                $parts = $below($candidate, $context);
                if (count($parts) < 3) {
                    continue;
                }
                $familySet = array_fill_keys($parts, true);
                $own = $this->setters[$context] ?? [];
                $live = function (string $method) use ($context): bool {
                    // a writing method counts unless it is the constructor or only constructors call it
                    if ($method === '__construct') {
                        return false;
                    }
                    $srcs = array_keys($this->callers[$context][$method] ?? []);
                    return !$srcs || array_diff($srcs, ['__construct']);
                };
                $chosen = null;
                foreach ($this->stateWrites as [$writer, $target, $name, $assigned, $wfile, $wline, $_caller]) {
                    if ($name === $field && isset($familySet[$assigned]) && $assigned !== $family && $assigned !== $candidate
                        && isset($familySet[$writer]) && $assigned !== $writer && in_array($target, [$context, null], true)) {
                        $chosen = [$wfile, $wline];
                        break;
                    }
                }
                if ($chosen === null) {
                    foreach ($this->setterCalls as [$writer, $target, $method, $assigned, $wfile, $wline, $_caller]) {
                        if (isset($familySet[$assigned]) && $assigned !== $family && $assigned !== $candidate
                            && ($own[$method] ?? null) === $field
                            && isset($familySet[$writer]) && $assigned !== $writer && in_array($target, [$context, null], true)) {
                            $chosen = [$wfile, $wline];
                            break;
                        }
                    }
                }
                if ($chosen === null) {
                    $byMethod = [];
                    foreach ($this->stateWrites as [$writer, $target, $name, $assigned, $_f, $_l, $caller]) {
                        if ($writer === $context && $target === $context && $name === $field && isset($familySet[$assigned])
                            && $assigned !== $family && $assigned !== $candidate && $live($caller)) {
                            $byMethod[$caller][$assigned] = true;
                        }
                    }
                    foreach ($this->setterCalls as [$writer, $target, $method, $assigned, $_f, $_l, $caller]) {
                        if ($writer === $context && $target === $context && ($own[$method] ?? null) === $field
                            && isset($familySet[$assigned]) && $assigned !== $family && $assigned !== $candidate && $live($caller)) {
                            $byMethod[$caller][$assigned] = true;
                        }
                    }
                    $all = [];
                    foreach ($byMethod as $assigned) {
                        $all += $assigned;
                    }
                    if (count($byMethod) >= 2 && count($all) >= 2) {
                        foreach ($this->stateWrites as [$writer, $target, $name, $assigned, $wfile, $wline, $caller]) {
                            if ($writer === $context && $target === $context && $name === $field && isset($byMethod[$caller])) {
                                $chosen = [$wfile, $wline];
                                break;
                            }
                        }
                        if ($chosen === null) {
                            foreach ($this->setterCalls as [$writer, $target, $method, $assigned, $wfile, $wline, $caller]) {
                                if ($writer === $context && $target === $context && isset($byMethod[$caller])) {
                                    $chosen = [$wfile, $wline];
                                    break;
                                }
                            }
                        }
                    }
                }
                if ($chosen !== null) {
                    $groups[$context.'|'.$candidate] ??= [$context, $candidate, $field, $chosen[0], $chosen[1], $parts];
                    break;
                }
            }
        }
        foreach ($groups as [$context, $family, $field, $file, $line, $parts]) {
            $records[$byName[$context]]['groups'][] = ['kind' => 'state', 'name' => strtr($family, '\\', '.'), 'file' => $file,
                'line' => $line, 'parts' => $parts];
        }
    }
}

return new StateSign();
