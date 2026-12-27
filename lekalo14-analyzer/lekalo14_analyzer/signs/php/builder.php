<?php
// Builder: a class has three or more fluent methods that set its own fields and give back itself,
// and a method makes another object from at least two of those fields and gives it back.
use PhpParser\Node;

class BuilderSign
{
    /** [owner, file, line] */
    private array $found = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        $classes = array_filter($finder->findInstanceOf($ast, Node\Stmt\Class_::class),
            fn (Node\Stmt\Class_ $class) => isset($class->namespacedName));
        foreach ($classes as $class) {
            $name = $class->namespacedName->toString();
            $methods = $class->getMethods();
            $fluent = [];
            foreach ($methods as $method) {
                $methodName = $method->name->toString();
                if ($method->isStatic() || str_starts_with($methodName, '__')) {
                    continue;
                }
                $stmts = $method->stmts ?? [];
                $last = $stmts[count($stmts) - 1] ?? null;
                if (!$last instanceof Node\Stmt\Return_ || $signs->variable($last->expr) !== 'this') {
                    continue;
                }
                $allThis = true;
                foreach ($finder->findInstanceOf($stmts, Node\Stmt\Return_::class) as $return) {
                    if ($signs->variable($return->expr) !== 'this') {
                        $allThis = false;
                        break;
                    }
                }
                if (!$allThis) {
                    continue;
                }
                $set = $this->setFields($method, $signs);
                if ($set) {
                    $fluent[$methodName] = $set;
                }
            }
            if (count($fluent) < 3) {
                continue;
            }
            $fluentFields = [];
            foreach ($fluent as $set) {
                foreach ($set as $field) {
                    $fluentFields[$field] = true;
                }
            }
            foreach ($methods as $method) {
                $methodName = $method->name->toString();
                if ($method->isStatic() || str_starts_with($methodName, '__') || isset($fluent[$methodName])) {
                    continue;
                }
                $made = $this->making($method, $name, $fluentFields, $signs);
                if ($made !== null) {
                    $this->found[$name] = [$file, $made['line']];
                    break;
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
        foreach ($this->found as $owner => [$file, $line]) {
            if (isset($byName[$owner])) {
                $records[$byName[$owner]]['groups'][] = ['kind' => 'builder', 'name' => strtr($owner, '\\', '.'),
                    'file' => $file, 'line' => $line, 'parts' => [$owner]];
            }
        }
    }

    /** The own fields a method sets or fills. */
    private function setFields(Node\Stmt\ClassMethod $method, PhpSigns $signs): array
    {
        $finder = $signs->finder();
        $set = [];
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            $field = $this->ownField($assign->var, $signs);
            if ($field !== null) {
                $set[$field] = true;
            }
        }
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\AssignOp::class) as $assign) {
            $field = $this->ownField($assign->var, $signs);
            if ($field !== null) {
                $set[$field] = true;
            }
        }
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\FuncCall::class) as $call) {
            if (!$call->name instanceof Node\Name || !in_array(strtolower($call->name->toString()),
                    ['array_push', 'array_unshift'], true) || !isset($call->args[0])) {
                continue;
            }
            $field = $this->ownField($call->args[0]->value, $signs);
            if ($field !== null) {
                $set[$field] = true;
            }
        }
        return array_keys($set);
    }

    private function ownField(Node $expr, PhpSigns $signs): ?string
    {
        while ($expr instanceof Node\Expr\ArrayDimFetch) {
            $expr = $expr->var;
        }
        return $signs->propertyIn($expr);
    }

    /** The line where a method gives back another object made from at least two fluent fields. */
    private function making(Node\Stmt\ClassMethod $method, string $owner, array $fluentFields, PhpSigns $signs): ?array
    {
        $finder = $signs->finder();
        $stmts = $method->stmts ?? [];
        $madeVars = [];
        $localFields = [];
        foreach ($finder->findInstanceOf($stmts, Node\Expr\Assign::class) as $assign) {
            $name = $signs->variable($assign->var);
            if ($name === null) {
                continue;
            }
            if ($assign->expr instanceof Node\Expr\New_ && $this->isAnother($assign->expr, $owner)) {
                $madeVars[$name] = $assign->expr;
            } else {
                unset($madeVars[$name]);
            }
            $fields = $this->fieldsIn($assign->expr, $signs);
            if ($assign->expr instanceof Node\Expr\Variable) {
                $from = $signs->variable($assign->expr);
                if ($from !== null && isset($localFields[$from])) {
                    $fields = array_merge($fields, $localFields[$from]);
                }
            }
            $localFields[$name] = array_values(array_unique($fields));
        }
        foreach ($finder->findInstanceOf($stmts, Node\Stmt\Return_::class) as $return) {
            $made = null;
            $madeVar = null;
            if ($return->expr instanceof Node\Expr\New_ && $this->isAnother($return->expr, $owner)) {
                $made = $return->expr;
            } elseif ($return->expr instanceof Node\Expr\Variable) {
                $name = $signs->variable($return->expr);
                if ($name !== null && isset($madeVars[$name])) {
                    $made = $madeVars[$name];
                    $madeVar = $name;
                }
            }
            if ($made === null) {
                continue;
            }
            $used = $this->fieldsIn($made, $signs);
            foreach ($finder->findInstanceOf($made, Node\Expr\Variable::class) as $var) {
                $name = $signs->variable($var);
                if ($name !== null && isset($localFields[$name])) {
                    $used = array_merge($used, $localFields[$name]);
                }
            }
            if ($madeVar !== null) {
                foreach ($finder->findInstanceOf($stmts, Node\Expr\Assign::class) as $assign) {
                    if ($this->rootVariable($assign->var, $signs) === $madeVar) {
                        $used = array_merge($used, $this->fieldsIn($assign->expr, $signs));
                    }
                }
                foreach ($finder->findInstanceOf($stmts, Node\Expr\MethodCall::class) as $call) {
                    if ($this->rootVariable($call->var, $signs) === $madeVar) {
                        foreach ($call->args as $arg) {
                            $used = array_merge($used, $this->fieldsIn($arg->value, $signs));
                        }
                    }
                }
            }
            $used = array_values(array_intersect(array_unique($used), array_keys($fluentFields)));
            if (count($used) >= 2) {
                return ['line' => $made->getStartLine()];
            }
        }
        return null;
    }

    private function isAnother(Node\Expr\New_ $new, string $owner): bool
    {
        if (!$new->class instanceof Node\Name) {
            return false;
        }
        $raw = ltrim($new->class->toString(), '\\');
        if (in_array(strtolower($raw), ['self', 'static', 'parent'], true)) {
            return false;
        }
        return $raw !== $owner;
    }

    private function rootVariable(Node $expr, PhpSigns $signs): ?string
    {
        while ($expr instanceof Node\Expr\ArrayDimFetch || $expr instanceof Node\Expr\PropertyFetch
            || $expr instanceof Node\Expr\NullsafePropertyFetch) {
            $expr = $expr->var;
        }
        return $signs->variable($expr);
    }

    /** The own fields named in an expression. */
    private function fieldsIn(Node $node, PhpSigns $signs): array
    {
        $fields = [];
        foreach ($signs->finder()->findInstanceOf($node, Node\Expr\PropertyFetch::class) as $fetch) {
            if ($signs->variable($fetch->var) === 'this' && $fetch->name instanceof Node\Identifier) {
                $fields[$fetch->name->toString()] = true;
            }
        }
        return array_keys($fields);
    }
}

return new BuilderSign();
