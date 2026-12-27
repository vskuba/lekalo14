<?php
// Identity map: a method takes an id, looks among the loaded objects of its own map
// and gives the found one; else it loads the object, keeps it under the same id
// and gives it. One object for one id.
use PhpParser\Node;

class IdentityMapSign
{
    /** [owner, file, line] */
    private array $found = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classes() as $class) {
            $name = $class->namespacedName->toString();
            foreach ($class->getMethods() as $method) {
                if ($method->isStatic() || !$method->getParams()) {
                    continue;
                }
                $line = $this->identityMap($method, $signs, $finder);
                if ($line !== null) {
                    $this->found[] = [$name, $file, $line];
                    break;
                }
            }
        }
    }

    /** The line of the map look when the method is an identity map, else null. */
    private function identityMap(Node\Stmt\ClassMethod $method, PhpSigns $signs, \PhpParser\NodeFinder $finder): ?int
    {
        if ($this->returnsPlain($method)) {
            return null; // a memo of plain data, not of objects
        }
        $stmts = $method->stmts ?? [];
        if (!$stmts) {
            return null;
        }
        $params = [];
        foreach ($method->getParams() as $param) {
            if ($param->var instanceof Node\Expr\Variable && is_string($param->var->name)) {
                $params[$param->var->name] = true;
            }
        }
        // a key is the parameter itself, or a local made from it by one conversion
        $derived = $params;
        foreach ($finder->findInstanceOf($stmts, Node\Expr\Assign::class) as $assign) {
            if (!$assign->var instanceof Node\Expr\Variable || !is_string($assign->var->name)
                || isset($derived[$assign->var->name])) {
                continue;
            }
            $rhs = $assign->expr;
            $one = $rhs instanceof Node\Expr\FuncCall || $rhs instanceof Node\Expr\MethodCall
                || $rhs instanceof Node\Expr\StaticCall;
            if (!$one) {
                continue;
            }
            foreach ($finder->findInstanceOf([$rhs], Node\Expr\Variable::class) as $var) {
                if (is_string($var->name) && isset($params[$var->name])) {
                    $derived[$assign->var->name] = true;
                    break;
                }
            }
        }
        // a look into the map: isset($this->map[$id]) with a return of the found entry
        foreach ($finder->findInstanceOf($stmts, Node\Expr\Isset_::class) as $isset) {
            foreach ($isset->vars as $var) {
                if (!$var instanceof Node\Expr\ArrayDimFetch || !$var->dim instanceof Node\Expr\Variable) {
                    continue;
                }
                $field = $signs->propertyIn($var->var);
                if ($field === null || !isset($derived[$var->dim->name])) {
                    continue;
                }
                $key = $var->dim->name;
                if (!$this->returnsEntry($method, $field, $key, $signs, $finder)) {
                    continue;
                }
                foreach ($this->putsAfter($method, $field, $key, $isset->getStartLine(), $signs, $finder) as $put) {
                    if ($this->loadsBetween($method, $isset->getStartLine(), $put, $finder)) {
                        return $isset->getStartLine();
                    }
                }
            }
        }
        return null;
    }

    /** Whether some return gives the map entry under the same key. */
    private function returnsEntry(Node\Stmt\ClassMethod $method, string $field, string $key, PhpSigns $signs,
        \PhpParser\NodeFinder $finder): bool
    {
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class) as $return) {
            $expr = $return->expr;
            if ($expr instanceof Node\Expr\ArrayDimFetch && $expr->dim instanceof Node\Expr\Variable
                && $expr->dim->name === $key && $signs->propertyIn($expr->var) === $field) {
                return true;
            }
        }
        return false;
    }

    /** Lines of puts of an object into the map under the same key, after the look. */
    private function putsAfter(Node\Stmt\ClassMethod $method, string $field, string $key, int $after, PhpSigns $signs,
        \PhpParser\NodeFinder $finder): array
    {
        $puts = [];
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            if ($assign->getStartLine() <= $after || !$assign->var instanceof Node\Expr\ArrayDimFetch
                || !$assign->var->dim instanceof Node\Expr\Variable || $assign->var->dim->name !== $key
                || $signs->propertyIn($assign->var->var) !== $field) {
                continue;
            }
            if ($assign->expr instanceof Node\Expr\New_ || $assign->expr instanceof Node\Expr\MethodCall
                || $assign->expr instanceof Node\Expr\StaticCall || $assign->expr instanceof Node\Expr\FuncCall
                || $assign->expr instanceof Node\Expr\Variable) {
                $puts[] = $assign->getStartLine();
            }
        }
        return $puts;
    }

    /** A call that reads a store between the look and the put: load, fetch, query, execute or open. */
    private function loadsBetween(Node\Stmt\ClassMethod $method, int $from, int $to, \PhpParser\NodeFinder $finder): bool
    {
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
            if ($call->getStartLine() <= $from || $call->getStartLine() >= $to || !$call->name instanceof Node\Identifier) {
                continue;
            }
            if (preg_match('/load|fetch|query|execute|open/i', $call->name->toString())) {
                return true;
            }
        }
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\StaticCall::class) as $call) {
            if ($call->getStartLine() <= $from || $call->getStartLine() >= $to || !$call->name instanceof Node\Identifier) {
                continue;
            }
            if (preg_match('/load|fetch|query|execute|open/i', $call->name->toString())) {
                return true;
            }
        }
        return false;
    }

    /** Whether the method's declared answer is plain data, not an object. */
    private function returnsPlain(Node\Stmt\ClassMethod $method): bool
    {
        $type = $method->getReturnType();
        if ($type instanceof Node\NullableType) {
            $type = $type->type;
        }
        if ($type instanceof Node\Identifier) {
            return true;
        }
        if ($type instanceof Node\UnionType) {
            foreach ($type->types as $part) {
                if ($part instanceof Node\Name) {
                    return false;
                }
            }
            return true;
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
        foreach ($this->found as [$name, $file, $line]) {
            if (!isset($byName[$name]) || isset($seen[$name])) {
                continue;
            }
            $seen[$name] = true;
            $records[$byName[$name]]['groups'][] = [
                'kind' => 'identity_map', 'name' => strtr($name, '\\', '.'), 'file' => $file, 'line' => $line,
                'parts' => [$name],
            ];
        }
    }
}

return new IdentityMapSign();
