<?php
// Command: classes of one contract of this project with one run method, keeping their
// data from the constructor, and an invoker that keeps such objects and calls the run
// method on them later, in another method than the one that put them there.
use PhpParser\Node;

class CommandSign
{
    /** contract => ['abstract' => [method => line]] */
    private array $contracts = [];
    /** class => ['parents' => [...], 'ctorParams' => int, 'methods' => [name => line], 'fields' => [field => [base, item, coll]]] */
    private array $classes = [];
    /** class => [field => ['put' => [method, paramType], 'call' => [method, methodName, line]]] */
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
                foreach ($class->getMethods() as $method) {
                    if ($method->isAbstract() || $method->stmts === null) {
                        $abstract[$method->name->toString()] = $method->getStartLine();
                    }
                }
                if ($abstract) {
                    $this->contracts[$name] = ['abstract' => $abstract];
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
            foreach ($class->getMethods() as $method) {
                $methodName = $method->name->toString();
                if ($methodName === '__construct') {
                    $ctorParams = count($method->getParams());
                    continue;
                }
                if ($method->stmts !== null) {
                    $methods[$methodName] = $method->getStartLine();
                }
            }
            $this->classes[$name] = ['parents' => $parents, 'ctorParams' => $ctorParams, 'methods' => $methods,
                'fields' => $signs->fieldsOf($name)];
            $this->keeps[$name] = $this->keeps($class, $signs, $finder);
        }
    }

    /** Fields kept from a parameter and called later, per field. */
    private function keeps(Node\Stmt\Class_ $class, PhpSigns $signs, \PhpParser\NodeFinder $finder): array
    {
        $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
        $keeps = [];
        foreach ($class->getMethods() as $method) {
            if ($method->stmts === null) {
                continue;
            }
            $methodName = $method->name->toString();
            $types = $signs->methodParamTypes($method, $signs->names(), $space);
            foreach ($finder->findInstanceOf($method->stmts, Node\Expr\Assign::class) as $assign) {
                $field = $signs->propertyIn($assign->var);
                if ($field === null || !$assign->expr instanceof Node\Expr\Variable) {
                    continue;
                }
                $type = $types[$assign->expr->name] ?? null;
                if ($type !== null) {
                    $keeps[$field]['put'] = [$methodName, $type];
                }
            }
            foreach ($finder->findInstanceOf($method->stmts, Node\Expr\MethodCall::class) as $call) {
                if (!$call->name instanceof Node\Identifier) {
                    continue;
                }
                $field = $signs->propertyIn($call->var);
                if ($field !== null) {
                    $keeps[$field]['call'] = [$methodName, $call->name->toString(), $call->getStartLine()];
                }
            }
            foreach ($finder->findInstanceOf($method->stmts, Node\Stmt\Foreach_::class) as $loop) {
                $field = $signs->propertyIn($loop->expr);
                if ($field === null || !$loop->valueVar instanceof Node\Expr\Variable) {
                    continue;
                }
                foreach ($finder->findInstanceOf($loop->stmts, Node\Expr\MethodCall::class) as $call) {
                    if ($call->name instanceof Node\Identifier && $call->var instanceof Node\Expr\Variable
                        && $call->var->name === $loop->valueVar->name) {
                        $keeps[$field]['call'] = [$methodName, $call->name->toString(), $call->getStartLine()];
                    }
                }
            }
        }
        return $keeps;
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
            foreach ($this->keeps as $owner => $fields) {
                if ($owner === $contract || in_array($owner, $impls, true) || !isset($byName[$owner])
                    || ($records[$byName[$owner]]['kind'] ?? null) !== 'class') {
                    continue;
                }
                foreach ($fields as $field => $keep) {
                    $types = $this->classes[$owner]['fields'][$field] ?? null;
                    if ($types === null || !in_array($contract, [$types[0], $types[1]], true)) {
                        continue;
                    }
                    if (($keep['put'][1] ?? null) !== $contract || ($keep['call'][1] ?? null) !== $run
                        || ($keep['put'][0] ?? null) === ($keep['call'][0] ?? null)) {
                        continue; // kept from a parameter of the contract, called later in another method
                    }
                    $invokers[] = [$owner, $keep['call'][2]];
                    break;
                }
            }
            if (!$invokers) {
                continue;
            }
            $line = PHP_INT_MAX;
            foreach ($invokers as [, $callLine]) {
                $line = min($line, $callLine);
            }
            $records[$byName[$contract]]['groups'][] = [
                'kind' => 'command', 'name' => strtr($contract, '\\', '.'), 'file' => $records[$byName[$contract]]['file'],
                'line' => $line, 'parts' => [$contract, ...$impls, ...array_column($invokers, 0)],
            ];
        }
    }
}

return new CommandSign();
