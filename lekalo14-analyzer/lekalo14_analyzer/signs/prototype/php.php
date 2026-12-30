<?php
// Prototype: a class gives copies of itself, and a kept object of its type asks for one.
use PhpParser\Node;

class PrototypeSign
{
    /** calls on a kept object: [called method, receiver class, file, line] */
    private array $keptCalls = [];
    /** clones of a kept object: [receiver class, file, line] */
    private array $keptClones = [];
    /** methods that give a copy: [class, method, file, line] */
    private array $copies = [];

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
                $local = $signs->methodParamTypes($method, $names, $space);
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                    if (!$call->name instanceof Node\Identifier) {
                        continue;
                    }
                    $kept = $this->keptReceiverType($signs, $call->var, $name, $method, $names, $fields, $local, $space);
                    if ($kept !== null) {
                        $this->keptCalls[] = [$call->name->toString(), $kept, $file, $call->getStartLine()];
                    }
                }
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Clone_::class) as $clone) {
                    $type = $this->keptReceiverType($signs, $clone->expr, $name, $method, $names, $fields, $local, $space);
                    if ($type !== null) {
                        $this->keptClones[] = [$type, $file, $clone->getStartLine()];
                    }
                }
                $this->readCopyMethod($signs, $method, $name, $file);
            }
        }
    }

    /** The class of a kept object an expression names, or null when it is not kept in a field or array. */
    private function keptReceiverType(PhpSigns $signs, Node $expr, string $class, ?Node\Stmt\ClassMethod $method,
        array $names, array $fields, array $local, string $space): ?string
    {
        if ($expr instanceof Node\Expr\PropertyFetch) {
            $prop = $signs->propertyIn($expr);
            if ($prop !== null && isset($fields[$prop])) {
                $info = $fields[$prop];
                if ($info[0] && !$info[2]) {
                    return $info[0];
                }
                return null;
            }
            if ($expr->name instanceof Node\Identifier) {
                $base = $signs->valueType($expr->var, $class, $method, $names, $fields, $local, $space);
                if ($base[0]) {
                    $field = $signs->fieldsOf($base[0])[$expr->name->toString()] ?? null;
                    if ($field !== null && $field[0] && !$field[2]) {
                        return $field[0];
                    }
                }
            }
            return null;
        }
        if ($expr instanceof Node\Expr\ArrayDimFetch) {
            $info = $signs->valueType($expr->var, $class, $method, $names, $fields, $local, $space);
            if ($info[1]) {
                return $info[1];
            }
            return $info[0] ?: null;
        }
        if ($expr instanceof Node\Expr\MethodCall && $expr->name instanceof Node\Identifier
            && in_array(strtolower($expr->name->toString()), ['get', 'first', 'last', 'pop', 'shift', 'find'], true)) {
            $info = $signs->valueType($expr->var, $class, $method, $names, $fields, $local, $space);
            if ($info[1]) {
                return $info[1];
            }
            return $info[0] ?: null;
        }

        return null;
    }

    /** A method that gives a copy of itself, not a new value built by changing the copy. */
    private function readCopyMethod(PhpSigns $signs, Node\Stmt\ClassMethod $method, string $class, string $file): void
    {
        $methodName = $method->name->toString();
        if ($methodName === '__construct' || in_array(strtolower($methodName), ['snapshot', 'save', 'memento'], true)) {
            return; // a copy handed out for later restoring is a memento, not a prototype
        }
        if ($methodName !== '__clone') {
            foreach ($method->params as $param) {
                if (!$param->variadic && $param->default === null) {
                    return;
                }
            }
        }
        if ($methodName === '__clone') {
            foreach ($signs->finder()->findInstanceOf($method->stmts ?? [], Node\Expr\Clone_::class) as $clone) {
                if ($signs->isKept($clone->expr)) {
                    $this->copies[] = [$class, $methodName, $file, $method->getStartLine()];
                    return;
                }
            }
            return;
        }
        $copied = $mutated = [];
        foreach ($signs->finder()->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            $name = $signs->variable($assign->var);
            if ($name !== null) {
                if ($assign->expr instanceof Node\Expr\Clone_ && $signs->variable($assign->expr->expr) === 'this') {
                    $copied[$name] = true;
                } else {
                    unset($copied[$name]);
                }
            } else {
                $root = $this->rootVariable($signs, $assign->var);
                if ($root !== null && isset($copied[$root])) {
                    $mutated[$root] = true;
                }
            }
        }
        foreach ($signs->finder()->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
            $root = $this->rootVariable($signs, $call->var);
            if ($root !== null && isset($copied[$root])) {
                $mutated[$root] = true;
            }
        }
        foreach ($signs->finder()->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class) as $return) {
            if ($return->expr instanceof Node\Expr\Clone_ && $signs->variable($return->expr->expr) === 'this') {
                $this->copies[] = [$class, $methodName, $file, $method->getStartLine()];
                return;
            }
            $name = $signs->variable($return->expr);
            if ($name !== null && isset($copied[$name]) && !isset($mutated[$name])) {
                $this->copies[] = [$class, $methodName, $file, $method->getStartLine()];
                return;
            }
        }
    }

    private function rootVariable(PhpSigns $signs, Node $node): ?string
    {
        while ($node instanceof Node\Expr\PropertyFetch || $node instanceof Node\Expr\ArrayDimFetch || $node instanceof Node\Expr\MethodCall) {
            $node = $node->var;
        }
        return $signs->variable($node);
    }

    /** A class gives copies of itself and a kept object of its type asks for one. */
    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $seen = [];
        foreach ($this->copies as [$class, $method, $file, $line]) {
            if (!isset($byName[$class]) || isset($seen[$class.'|'.$method])) {
                continue;
            }
            $kind = $records[$byName[$class]]['kind'] ?? null;
            if (in_array($kind, ['interface', 'module'], true)) {
                continue;
            }
            $ok = false;
            if ($method === '__clone') {
                foreach ($this->keptClones as [$receiver, $cfile, $cline]) {
                    if ($receiver === $class || in_array($class, $signs->above($records, $byName, $receiver), true)) {
                        $ok = true;
                        break;
                    }
                }
            } else {
                foreach ($this->keptCalls as [$called, $receiver, $cfile, $cline]) {
                    if ($called === $method && ($receiver === $class || in_array($class, $signs->above($records, $byName, $receiver), true))) {
                        $ok = true;
                        break;
                    }
                }
            }
            if ($ok) {
                $seen[$class.'|'.$method] = true;
                $records[$byName[$class]]['groups'][] = ['kind' => 'prototype',
                    'name' => strtr($class, '\\', '.').'::'.$method, 'file' => $file, 'line' => $line, 'parts' => [$class]];
            }
        }
    }
}

return new PrototypeSign();
