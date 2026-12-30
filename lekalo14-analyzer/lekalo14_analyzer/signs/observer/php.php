<?php
// Observer: a class keeps a list of objects or functions, a method puts a parameter into it, another loops over it
// and calls every kept one as a statement whose result nobody uses.
use PhpParser\Node;

class ObserverSign
{
    /** [owner, field, types, called method, enclosing method, file, line] */
    private array $calls = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        $names = $signs->names();
        $classes = $signs->classes();
        foreach ($classes as $class) {
            $name = $class->namespacedName->toString();
            $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
            $fields = $signs->fieldsOf($name);
            $lists = [];
            foreach ($fields as $field => [$base, $item, $coll]) {
                if ($coll || ($base !== null && $this->isObjectStorage($base))) {
                    $lists[$field] = [$base, $item];
                }
            }
            if (!$lists) {
                continue;
            }
            $methods = $class->getMethods();
            $paramTypes = [];
            foreach ($methods as $method) {
                $paramTypes[$method->name->toString()] = $signs->parameterTypes($method, $names, $space);
            }
            $puts = [];
            foreach ($methods as $method) {
                if (!$method->params || strtolower($method->name->toString()) === '__construct') {
                    continue; // subscribers given once by the constructor are not added by a method
                }
                $methodName = $method->name->toString();
                $types = $paramTypes[$methodName];
                $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, $lists, $types, &$puts): void {
                    if ($node instanceof Node\Expr\Assign) {
                        $field = $this->ownField($node->var, $signs);
                        if ($field !== null && isset($lists[$field])) {
                            $value = $signs->variable($node->expr);
                            if ($value !== null && array_key_exists($value, $types)) {
                                $puts[$field][] = $types[$value];
                            }
                        }
                    } elseif ($node instanceof Node\Expr\MethodCall && $node->name instanceof Node\Identifier
                        && strtolower($node->name->toString()) === 'attach') {
                        $field = $this->ownField($node->var, $signs);
                        if ($field !== null && isset($lists[$field]) && $lists[$field][0] !== null
                            && $this->isObjectStorage($lists[$field][0])) {
                            $value = $signs->variable($node->args[0]->value ?? null);
                            if ($value !== null && array_key_exists($value, $types)) {
                                $puts[$field][] = $types[$value];
                            }
                        }
                    } elseif ($node instanceof Node\Expr\FuncCall && $node->name instanceof Node\Name
                        && strtolower($node->name->toString()) === 'array_push' && count($node->args) > 1) {
                        $field = $this->ownField($node->args[0]->value, $signs);
                        if ($field !== null && isset($lists[$field])) {
                            foreach (array_slice($node->args, 1) as $arg) {
                                $value = $signs->variable($arg->value);
                                if ($value !== null && array_key_exists($value, $types)) {
                                    $puts[$field][] = $types[$value];
                                }
                            }
                        }
                    }
                });
            }
            // A list the class empties itself is a stack or queue of its own work, not a set of subscribers.
            $emptied = [];
            foreach ($methods as $method) {
                $copies = $this->fieldCopies($method, $signs);
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\FuncCall::class) as $call) {
                    if (!$call->name instanceof Node\Name
                        || !in_array(strtolower($call->name->getLast()), ['array_shift', 'array_pop', 'array_splice'], true)
                        || !isset($call->args[0])) {
                        continue;
                    }
                    $field = $this->ownField($call->args[0]->value, $signs);
                    if ($field === null) {
                        $name = $signs->variable($call->args[0]->value);
                        $field = $name !== null ? ($copies[$name] ?? null) : null;
                    }
                    if ($field !== null && isset($lists[$field])) {
                        $emptied[$field] = true;
                    }
                }
            }
            $puts = array_diff_key($puts, $emptied);
            if (!$puts) {
                continue;
            }
            // A kept field that some method reads (a used answer or a property) is read, not notified.
            $readFields = [];
            foreach ($methods as $method) {
                $copies = $this->fieldCopies($method, $signs);
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Foreach_::class) as $loop) {
                    $field = $this->loopField($loop->expr, $signs, $copies);
                    if ($field !== null && isset($puts[$field])) {
                        $part = $signs->variable($loop->valueVar);
                        if ($part !== null && !$this->onlyNotifies($loop, $part, $signs)) {
                            $readFields[$field] = true;
                        }
                    }
                }
                $direct = [];
                $this->scanNodes($method->stmts ?? [], function (Node $node) use (&$direct): void {
                    if ($node instanceof Node\Stmt\Expression) {
                        $direct[spl_object_id($node->expr)] = true;
                    }
                });
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                    $field = $this->fieldOfReceiver($call, $signs);
                    if ($field !== null && isset($puts[$field]) && !isset($direct[spl_object_id($call)])) {
                        $readFields[$field] = true;
                    }
                }
            }
            foreach ($methods as $method) {
                $copies = $this->fieldCopies($method, $signs);
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Foreach_::class) as $loop) {
                    $field = $this->loopField($loop->expr, $signs, $copies);
                    if ($field === null || !isset($puts[$field]) || isset($readFields[$field])) {
                        continue;
                    }
                    $part = $signs->variable($loop->valueVar);
                    if ($part === null || $this->builtForLoop($method, $loop, $part, $signs)) {
                        continue; // an object built here and handed on is a build, not a notice
                    }
                    $found = $this->observerCall($loop->stmts, $part, $signs);
                    if ($found === null) {
                        continue;
                    }
                    $types = array_values(array_filter($puts[$field], fn (?string $one) => $one !== null && $one !== ''));
                    if ($lists[$field][1] !== null) {
                        $types[] = $lists[$field][1];
                    }
                    $this->calls[] = [$name, $field, array_values(array_unique($types)), $found['method'],
                        $method->name->toString(), $file, $found['line']];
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
        $children = $signs->childrenOf($records);
        $groups = [];
        foreach ($this->calls as [$owner, $field, $types, $called, $enclosing, $file, $line]) {
            if (!isset($byName[$owner])) {
                continue;
            }
            if ($called !== null && $called === $enclosing) {
                continue; // a composite calls the same method on its parts
            }
            $chosen = null;
            foreach ($types as $type) {
                if (isset($byName[$type]) && (in_array($records[$byName[$type]]['kind'] ?? null, ['interface', 'abstract'], true)
                        || !empty($children[$type]))) {
                    $chosen = $type;
                    break;
                }
            }
            $ownerRecord = $records[$byName[$owner]];
            $ownPart = false;
            foreach ($types as $type) {
                if (!isset($byName[$type])) {
                    continue;
                }
                $item = $records[$byName[$type]];
                if (in_array($owner, $item['ctor'] ?? [], true)
                    || in_array($type, $ownerRecord['new'] ?? [], true)) {
                    $ownPart = true;
                    break;
                }
            }
            if ($ownPart) {
                continue; // the kept objects are this class's own parts, made by it or holding it
            }
            $parts = [$owner];
            if ($chosen !== null) {
                $parts = array_merge($parts, $this->below($chosen, $records, $byName, $children));
            }
            if (!isset($groups[$owner])) {
                $groups[$owner] = [$file, $line, $parts];
            } else {
                $groups[$owner][2] = array_merge($groups[$owner][2], $parts);
            }
        }
        foreach ($groups as $owner => [$file, $line, $parts]) {
            $parts = array_values(array_unique($parts));
            sort($parts);
            $records[$byName[$owner]]['groups'][] = ['kind' => 'observer', 'name' => strtr($owner, '\\', '.'),
                'file' => $file, 'line' => $line, 'parts' => $parts];
        }
    }

    /** A loop over a kept field that only calls each one as a statement of its own. */
    private function onlyNotifies(Node\Stmt\Foreach_ $loop, string $part, PhpSigns $signs): bool
    {
        $receivers = $uses = $direct = $calls = [];
        $this->scanNodes($loop->stmts, function (Node $node) use ($part, $signs, &$receivers, &$uses, &$direct, &$calls): void {
            if ($node instanceof Node\Stmt\Expression) {
                $direct[spl_object_id($node->expr)] = true;
            }
            if (($node instanceof Node\Expr\MethodCall || $node instanceof Node\Expr\NullsafeMethodCall)
                && $signs->variable($node->var) === $part) {
                $receivers[spl_object_id($node->var)] = true;
                $calls[spl_object_id($node)] = true;
            } elseif ($node instanceof Node\Expr\FuncCall && $signs->variable($node->name ?? null) === $part) {
                $receivers[spl_object_id($node->name)] = true;
                $calls[spl_object_id($node)] = true;
            }
            if ($node instanceof Node\Expr\Variable && $signs->variable($node) === $part) {
                $uses[spl_object_id($node)] = true;
            }
        });
        foreach (array_keys($calls) as $id) {
            if (!isset($direct[$id])) {
                return false; // the answer is used, not thrown away
            }
        }
        return count($uses) === count($receivers);
    }

    /** The own field a call goes on, when it goes on a kept field directly. */
    private function fieldOfReceiver(Node\Expr\MethodCall $call, PhpSigns $signs): ?string
    {
        if ($call->var instanceof Node\Expr\PropertyFetch && $signs->variable($call->var->var) === 'this'
            && $call->var->name instanceof Node\Identifier) {
            return $call->var->name->toString();
        }
        return null;
    }

    /** A local made in the method, handed to the kept ones in the loop and used after it. */
    private function builtForLoop(Node\Stmt\ClassMethod $method, Node\Stmt\Foreach_ $loop, string $part,
        PhpSigns $signs): bool
    {
        $made = [];
        $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, $loop, &$made): void {
            if ($node instanceof Node\Expr\Assign && $node->expr instanceof Node\Expr\New_
                && $node->getStartLine() < $loop->getStartLine()) {
                $name = $signs->variable($node->var);
                if ($name !== null) {
                    $made[$name] = true;
                }
            }
        });
        if (!$made) {
            return false;
        }
        $handed = [];
        $this->scanNodes($loop->stmts, function (Node $node) use ($part, $signs, $made, &$handed): void {
            $isPart = ($node instanceof Node\Expr\MethodCall || $node instanceof Node\Expr\NullsafeMethodCall)
                && $signs->variable($node->var) === $part;
            $isPart = $isPart || ($node instanceof Node\Expr\FuncCall && $signs->variable($node->name ?? null) === $part);
            if (!$isPart) {
                return;
            }
            foreach ($node->args as $arg) {
                $name = $signs->variable($arg->value);
                if ($name !== null && isset($made[$name])) {
                    $handed[$name] = true;
                }
            }
        });
        if (!$handed) {
            return false;
        }
        $used = false;
        $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, $loop, $handed, &$used): void {
            if ($used || !$node instanceof Node\Expr\Variable || $node->getStartLine() <= $loop->getEndLine()) {
                return;
            }
            $name = $signs->variable($node);
            if ($name !== null && isset($handed[$name])) {
                $used = true;
            }
        });
        return $used;
    }

    /** The classes that implement a type of this project. */
    private function below(string $type, array $records, array $byName, array $children): array
    {
        $parts = [];
        for ($queue = [$type], $seen = [$type => true]; $queue;) {
            $name = array_pop($queue);
            foreach ($children[$name] ?? [] as $child) {
                if (isset($seen[$child])) {
                    continue;
                }
                $seen[$child] = true;
                $queue[] = $child;
                if (isset($byName[$child]) && ($records[$byName[$child]]['kind'] ?? null) === 'class') {
                    $parts[] = $child;
                }
            }
        }
        return $parts;
    }

    private function isObjectStorage(string $type): bool
    {
        $short = substr(strrchr('\\'.$type, '\\'), 1);
        return $short === 'SplObjectStorage';
    }

    /** The own field a property fetch or an element of it names. */
    private function ownField(Node $expr, PhpSigns $signs): ?string
    {
        while ($expr instanceof Node\Expr\ArrayDimFetch) {
            $expr = $expr->var;
        }
        return $signs->propertyIn($expr);
    }

    /** Variables of a method that hold a list field, name => field. */
    private function fieldCopies(Node\Stmt\ClassMethod $method, PhpSigns $signs): array
    {
        $copies = [];
        $this->scanNodes($method->stmts ?? [], function (Node $node) use ($signs, &$copies): void {
            if ($node instanceof Node\Expr\Assign) {
                $name = $signs->variable($node->var);
                if ($name !== null) {
                    $field = $this->ownField($node->expr, $signs);
                    if ($field !== null) {
                        $copies[$name] = $field;
                    } else {
                        unset($copies[$name]);
                    }
                }
            }
        });
        return $copies;
    }

    private function loopField(Node $expr, PhpSigns $signs, array $copies): ?string
    {
        $field = $this->ownField($expr, $signs);
        if ($field !== null) {
            return $field;
        }
        $name = $signs->variable($expr);
        return $name !== null ? ($copies[$name] ?? null) : null;
    }

    /** The first direct call on the loop variable, when every call on it is a statement of its own. */
    private function observerCall(array $stmts, string $part, PhpSigns $signs): ?array
    {
        $direct = $calls = [];
        $stopped = false;
        $this->scanNodes($stmts, function (Node $node) use ($part, $signs, &$direct, &$calls, &$stopped): void {
            if ($node instanceof Node\Stmt\Return_ || $node instanceof Node\Stmt\Break_
                || $node instanceof Node\Stmt\Continue_) {
                $stopped = true;
            } elseif ($node instanceof Node\Stmt\Expression && $this->isPartCall($node->expr, $part, $signs)) {
                $direct[spl_object_id($node->expr)] = true;
            } elseif ($this->isPartCall($node, $part, $signs)) {
                $calls[] = $node;
            }
        });
        if ($stopped || !$calls) {
            return null;
        }
        foreach ($calls as $call) {
            if (!isset($direct[spl_object_id($call)])) {
                return null; // the answer is used, gathered, or decides the way
            }
        }
        $first = $calls[0];
        $method = null;
        if ($first instanceof Node\Expr\MethodCall || $first instanceof Node\Expr\NullsafeMethodCall) {
            if (!$first->name instanceof Node\Identifier) {
                return null; // forwarding a caller-chosen method name is a composite, not a notification
            }
            $method = $first->name->toString();
        }
        return ['line' => $first->getStartLine(), 'method' => $method];
    }

    private function isPartCall(Node $node, string $part, PhpSigns $signs): bool
    {
        if ($node instanceof Node\Expr\MethodCall || $node instanceof Node\Expr\NullsafeMethodCall) {
            return $signs->variable($node->var) === $part;
        }
        if ($node instanceof Node\Expr\FuncCall) {
            return $signs->variable($node->name) === $part;
        }
        return false;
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

return new ObserverSign();
