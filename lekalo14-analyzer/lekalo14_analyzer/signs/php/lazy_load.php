<?php
// Lazy load: a method looks whether a field (or a key of its own field) is empty,
// makes an object only then, keeps it there and gives it back. Same field, same method.
use PhpParser\Node;

class LazyLoadSign
{
    /** [owner, file, method, field, line] */
    private array $found = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classes() as $class) {
            $name = $class->namespacedName->toString();
            foreach ($class->getMethods() as $method) {
                if ($method->isStatic()) {
                    continue;
                }
                if ($this->returnsPlain($method)) {
                    continue; // a number, text or counted result is not an object
                }
                foreach ($method->getParams() as $param) {
                    if ($param->default === null && !$param->variadic) {
                        continue 2; // a required argument makes a cache by key, not a lazy load
                    }
                }
                $hit = $this->lazy($method, $signs, $finder);
                if ($hit !== null) {
                    $this->found[] = [$name, $file, $method->name->toString(), $hit[0], $hit[1]];
                }
            }
        }
    }

    /** [field, line] when the method lazily fills a field with an object and gives it. */
    private function lazy(Node\Stmt\ClassMethod $method, PhpSigns $signs, \PhpParser\NodeFinder $finder): ?array
    {
        $stmts = $method->stmts ?? [];
        if (!$stmts) {
            return null;
        }
        // shape 1: return $this->x ??= <object maker>; or $this->x[key] ??= ...
        foreach ($this->shallow($stmts, [Node\Expr\AssignOp\Coalesce::class]) as $assign) {
            $field = $this->fieldOf($assign->var, $signs);
            if ($field !== null && $this->makesObject($assign->expr, $signs) && $this->gives($method, $assign, $signs, $finder)
                && !$this->dimFromCaller($assign->var, $method, $finder)
                && !$this->keyedByCaller($method, $finder)) {
                return [$field, $assign->getStartLine()];
            }
        }
        // shape 2: if (empty check on $this->x) { $this->x = <object maker>; } ... return $this->x;
        foreach ($this->shallow($stmts, [Node\Stmt\If_::class]) as $if) {
            $field = $this->emptyField($if->cond, $signs);
            if ($field === null) {
                continue;
            }
            foreach ($finder->findInstanceOf($if->stmts, Node\Expr\Assign::class) as $assign) {
                if ($this->fieldOf($assign->var, $signs) === $field && $this->makesObject($assign->expr, $signs)
                    && !$this->dimFromCaller($assign->var, $method, $finder)
                    && !$this->keyedByCaller($method, $finder)) {
                    $returns = $finder->findInstanceOf($stmts, Node\Stmt\Return_::class);
                    foreach ($returns as $return) {
                        if ($this->fieldOf($return->expr, $signs) === $field) {
                            return [$field, $assign->getStartLine()];
                        }
                    }
                }
            }
        }
        return null;
    }

    /** Nodes of the wanted kinds in the method's own body, not inside nested classes or closures. */
    private function shallow(array $stmts, array $wanted): array
    {
        $out = [];
        $walk = function (Node $node) use (&$walk, &$out, $wanted): void {
            if (in_array(get_class($node), $wanted, true)) {
                $out[] = $node;
            }
            if ($node instanceof Node\Stmt\ClassLike || $node instanceof Node\Expr\Closure
                || $node instanceof Node\Expr\ArrowFunction || $node instanceof Node\Stmt\Function_) {
                return;
            }
            foreach ($node->getSubNodeNames() as $sub) {
                $child = $node->$sub;
                if ($child instanceof Node) {
                    $walk($child);
                } elseif (is_array($child)) {
                    foreach ($child as $one) {
                        if ($one instanceof Node) {
                            $walk($one);
                        }
                    }
                }
            }
        };
        foreach ($stmts as $stmt) {
            if ($stmt instanceof Node) {
                $walk($stmt);
            }
        }
        return $out;
    }

    /** Whether the method's declared answer is plain data, not an object. */
    private function returnsPlain(Node\Stmt\ClassMethod $method): bool
    {
        $type = $method->getReturnType();
        if ($type instanceof Node\NullableType) {
            $type = $type->type;
        }
        return $type instanceof Node\Identifier;
    }

    /** Whether a keyed field takes its key from a caller argument of the method. */
    private function dimFromCaller(?Node $expr, Node\Stmt\ClassMethod $method, \PhpParser\NodeFinder $finder): bool
    {
        if (!$expr instanceof Node\Expr\ArrayDimFetch || $expr->dim === null) {
            return false;
        }
        $params = [];
        foreach ($method->getParams() as $param) {
            if ($param->var instanceof Node\Expr\Variable && is_string($param->var->name)) {
                $params[$param->var->name] = true;
            }
        }
        foreach ($finder->findInstanceOf([$expr->dim], Node\Expr\Variable::class) as $var) {
            if (is_string($var->name) && isset($params[$var->name])) {
                return true;
            }
        }
        return false;
    }

    /** Any keyed access in the method whose key comes from a caller argument. */
    private function keyedByCaller(Node\Stmt\ClassMethod $method, \PhpParser\NodeFinder $finder): bool
    {
        foreach ($this->shallow($method->stmts ?? [], [Node\Expr\ArrayDimFetch::class]) as $dim) {
            if ($this->dimFromCaller($dim, $method, $finder)) {
                return true;
            }
        }
        return false;
    }

    /** The field of a $this->x or $this->x[key] expression, or null. */
    private function fieldOf(?Node $expr, PhpSigns $signs): ?string
    {
        while ($expr instanceof Node\Expr\ArrayDimFetch) {
            $expr = $expr->var;
        }
        return $expr instanceof Node\Expr\PropertyFetch ? $signs->propertyIn($expr) : null;
    }

    /** The field checked as empty by a condition: null ===, !isset, !$this->x, empty(...). */
    private function emptyField(Node $cond, PhpSigns $signs): ?string
    {
        if ($cond instanceof Node\Expr\BooleanNot) {
            $inner = $cond->expr;
            if ($inner instanceof Node\Expr\Isset_) {
                foreach ($inner->vars as $var) {
                    if (($field = $this->fieldOf($var->value ?? $var, $signs)) !== null) {
                        return $field;
                    }
                }
            }
            return $this->fieldOf($inner, $signs);
        }
        if ($cond instanceof Node\Expr\BinaryOp\Identical && ($this->isNull($cond->left) || $this->isNull($cond->right))) {
            return $this->fieldOf($this->isNull($cond->left) ? $cond->right : $cond->left, $signs);
        }
        if ($cond instanceof Node\Expr\FuncCall && $cond->name instanceof Node\Name
            && strtolower($cond->name->toString()) === 'empty' && $cond->args) {
            return $this->fieldOf($cond->args[0]->value, $signs);
        }
        return null;
    }

    private function isNull(Node $node): bool
    {
        return $node instanceof Node\Expr\ConstFetch && strtolower($node->name->toString()) === 'null';
    }

    /** An expression that makes an object: a class call, or a call known to give one. */
    private function makesObject(Node $expr, PhpSigns $signs): bool
    {
        if ($expr instanceof Node\Expr\New_) {
            return true;
        }
        if ($expr instanceof Node\Expr\StaticCall || $expr instanceof Node\Expr\FuncCall
            || $expr instanceof Node\Expr\MethodCall || $expr instanceof Node\Expr\NullsafeMethodCall) {
            if ($expr->name instanceof Node\Identifier && preg_match('/^(is|has|can|should)[A-Z]/', $expr->name->toString())) {
                return false; // isX() and hasX() give bools, not objects
            }
            return true; // a call that gives an object back; a number or text call is ruled out by the return
        }
        return false;
    }

    /** The method gives the field back: a return of the assignment's field, or the ??= itself is returned. */
    private function gives(Node\Stmt\ClassMethod $method, Node $assign, PhpSigns $signs, \PhpParser\NodeFinder $finder): bool
    {
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class) as $return) {
            if ($return->expr === $assign) {
                return true;
            }
            if ($return->expr instanceof Node\Expr\AssignOp\Coalesce && $return->expr === $assign) {
                return true;
            }
        }
        return false;
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $seen = [];
        foreach ($this->found as [$name, $file, $method, $field, $line]) {
            if (!isset($byName[$name]) || isset($seen[$name . '|' . $field])) {
                continue;
            }
            $seen[$name . '|' . $field] = true;
            $records[$byName[$name]]['groups'][] = [
                'kind' => 'lazy_load', 'name' => strtr($name, '\\', '.'), 'file' => $file, 'line' => $line,
                'parts' => [$name],
            ];
        }
    }
}

return new LazyLoadSign();
