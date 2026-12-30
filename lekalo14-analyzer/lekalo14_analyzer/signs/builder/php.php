<?php
// Builder: a class has three or more fluent methods that set its own fields and give back itself,
// and a method makes another object from at least two of those fields and gives it back.
use PhpParser\Node;

class BuilderSign
{
    /** [owner, file, line] */
    private array $found = [];
    /** class => [resolved parent names] for the class declarations of this file */
    private array $known = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        $classes = $signs->classes();
        $this->known = [];
        foreach ($signs->classLikes() as $like) {
            $parents = [];
            if ($like instanceof Node\Stmt\Class_) {
                foreach ($like->implements as $type) {
                    $parents[] = ltrim($type->toString(), '\\');
                }
                if ($like->extends instanceof Node\Name) {
                    $parents[] = ltrim($like->extends->toString(), '\\');
                }
            } elseif ($like instanceof Node\Stmt\Interface_) {
                foreach ($like->extends as $type) {
                    $parents[] = ltrim($type->toString(), '\\');
                }
            }
            $this->known[strtolower($like->namespacedName->toString())] = $parents;
        }
        foreach ($classes as $class) {
            $name = $class->namespacedName->toString();
            $methods = $class->getMethods();
            $fluent = [];
            $immutable = [];
            foreach ($methods as $method) {
                $methodName = $method->name->toString();
                if ($method->isStatic() || str_starts_with($methodName, '__')) {
                    continue;
                }
                $stmts = $method->stmts ?? [];
                $returns = $finder->findInstanceOf($stmts, Node\Stmt\Return_::class);
                if (!$returns) {
                    continue;
                }
                $allThis = true;
                foreach ($returns as $return) {
                    if ($signs->variable($return->expr) !== 'this') {
                        $allThis = false;
                        break;
                    }
                }
                if ($allThis) {
                    $set = $this->setFields($method, $signs);
                    if ($set) {
                        $fluent[$methodName] = $set;
                    }
                    continue;
                }
                $cloneSet = $this->cloneSet($method, $signs);
                if ($cloneSet) {
                    $fluent[$methodName] = $cloneSet;
                    continue;
                }
                if ($this->returnsNewSelfWithParam($method, $name, $signs)) {
                    $immutable[$methodName] = true;
                }
            }
            if (count($fluent) < 3 && count($immutable) < 3) {
                continue;
            }
            $publicMethods = 0;
            foreach ($methods as $method) {
                if (!$method->isStatic() && $method->isPublic()
                    && !str_starts_with($method->name->toString(), '__')) {
                    $publicMethods++;
                }
            }
            if (2 * (count($fluent) + count($immutable)) <= $publicMethods) {
                continue; // a class whose public methods mostly do other work is no builder
            }
            $fluentFields = [];
            foreach ($fluent as $set) {
                foreach ($set as $field) {
                    $fluentFields[$field] = true;
                }
            }
            if (count($fluent) < 3) {
                // an unchangeable builder hands each new value through its constructor
                foreach ($class->getProperties() as $property) {
                    $fluentFields[$property->props[0]->name->toString()] = true;
                }
            }
            foreach ($methods as $method) {
                $methodName = $method->name->toString();
                if ($method->isStatic() || !$method->isPublic()
                    || str_starts_with($methodName, '__') || isset($fluent[$methodName])) {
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

    /** A method that only gives back a changed clone of itself, setting fields on the clone. */
    private function cloneSet(Node\Stmt\ClassMethod $method, PhpSigns $signs): ?array
    {
        $finder = $signs->finder();
        $clones = [];
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            if ($assign->expr instanceof Node\Expr\Clone_ && $signs->variable($assign->expr->expr) === 'this') {
                $name = $signs->variable($assign->var);
                if ($name !== null) {
                    $clones[$name] = true;
                }
            }
        }
        if (!$clones) {
            return null;
        }
        $returns = $finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class);
        if (!$returns) {
            return null;
        }
        foreach ($returns as $return) {
            $name = $signs->variable($return->expr);
            if ($name === null || !isset($clones[$name])) {
                return null;
            }
        }
        $set = [];
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            if ($assign->var instanceof Node\Expr\PropertyFetch && $assign->var->name instanceof Node\Identifier
                && $signs->variable($assign->var->var) !== null
                && isset($clones[$signs->variable($assign->var->var)])) {
                $set[$assign->var->name->toString()] = true;
            }
        }
        return $set ? array_keys($set) : null;
    }

    /** A method that only gives back a new copy of its own class, carrying a parameter. */
    private function returnsNewSelfWithParam(Node\Stmt\ClassMethod $method, string $owner, PhpSigns $signs): bool
    {
        $returns = $signs->finder()->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class);
        if (!$returns || !$method->params) {
            return false;
        }
        $params = [];
        foreach ($method->params as $param) {
            $name = $signs->variable($param->var);
            if ($name !== null) {
                $params[$name] = true;
            }
        }
        $carries = false;
        foreach ($returns as $return) {
            $expr = $return->expr;
            if (!$expr instanceof Node\Expr\New_ || !$expr->class instanceof Node\Name) {
                return false;
            }
            $raw = strtolower(ltrim($expr->class->toString(), '\\'));
            if (!in_array($raw, ['self', 'static', $owner, strtolower($owner)], true)) {
                return false;
            }
            foreach ($signs->finder()->findInstanceOf($expr, Node\Expr\Variable::class) as $var) {
                $name = $signs->variable($var);
                if ($name !== null && isset($params[$name])) {
                    $carries = true;
                }
            }
        }
        return $carries;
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
        if ($this->isIterator($raw)) {
            return false; // giving the parts out as an iterator builds nothing
        }
        return strtolower($raw) !== strtolower($owner);
    }

    /** Whether the class made is an Iterator, by its declaration or by the standard library. */
    private function isIterator(string $type): bool
    {
        $low = strtolower(ltrim($type, '\\'));
        if (isset($this->known[$low])) {
            foreach ($this->known[$low] as $parent) {
                $name = strtolower(ltrim($parent, '\\'));
                if ($name === 'iterator') {
                    return true;
                }
                if ($this->isIterator($name)) {
                    return true;
                }
            }
            return false;
        }
        $short = substr(strrchr('\\'.$low, '\\'), 1);
        if (class_exists($short, false) && is_a($short, \Iterator::class, true)) {
            return true;
        }
        return class_exists($low, false) && is_a($low, \Iterator::class, true);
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
