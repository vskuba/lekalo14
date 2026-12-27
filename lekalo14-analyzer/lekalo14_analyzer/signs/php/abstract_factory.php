<?php
// Abstract factory: a contract of this project with two or more abstract methods giving
// different kinds of objects, and at least two implementations that make and give them.
use PhpParser\Node;

class AbstractFactorySign
{
    /** contract => [method => class return type] */
    private array $contracts = [];
    /** class => [method => ['made' => class, 'line' => int]] */
    private array $makers = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classLikes() as $class) {
            $name = $class->namespacedName->toString();
            $isContract = $class instanceof Node\Stmt\Interface_
                || ($class instanceof Node\Stmt\Class_ && $class->isAbstract());
            if ($isContract) {
                $methods = [];
                $every = true;
                foreach ($class->getMethods() as $method) {
                    if (!$method->isAbstract() && ($method->stmts ?? []) !== []) {
                        continue; // interface methods have no body at all
                    }
                    $type = $this->returnClass($method);
                    if ($type === null) {
                        $every = false; // every contract method must make an object
                        continue;
                    }
                    $methods[$method->name->toString()] = $type;
                }
                if ($every && count($methods) >= 2 && count(array_unique($methods)) >= 2) {
                    $this->contracts[$name] = $methods;
                }
                continue;
            }
            if (!$class instanceof Node\Stmt\Class_) {
                continue;
            }
            foreach ($class->getMethods() as $method) {
                if ($method->isAbstract() || $method->isStatic()) {
                    continue;
                }
                $make = $this->makes($method, $finder);
                if ($make !== null) {
                    $this->makers[$name][$method->name->toString()] = $make;
                }
            }
        }
    }

    /** The class a method gives back, or null for plain data. */
    private function returnClass(Node\Stmt\ClassMethod $method): ?string
    {
        $type = $method->getReturnType();
        if ($type instanceof Node\Name) {
            return ltrim($type->toString(), '\\');
        }
        if ($type instanceof Node\NullableType && $type->type instanceof Node\Name) {
            return ltrim($type->type->toString(), '\\');
        }
        return null;
    }

    /** A `return new X(...)`, directly or through a local holding the new object. */
    private function makes(Node\Stmt\ClassMethod $method, \PhpParser\NodeFinder $finder): ?array
    {
        $madeVars = [];
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            $name = $assign->var instanceof Node\Expr\Variable ? $assign->var->name : null;
            if ($name !== null && $assign->expr instanceof Node\Expr\New_ && $assign->expr->class instanceof Node\Name) {
                $madeVars[$name] = $assign->expr;
            } elseif ($name !== null) {
                unset($madeVars[$name]);
            }
        }
        foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class) as $return) {
            $new = null;
            if ($return->expr instanceof Node\Expr\New_ && $return->expr->class instanceof Node\Name) {
                $new = $return->expr;
            } elseif ($return->expr instanceof Node\Expr\Variable && isset($madeVars[$return->expr->name])) {
                $new = $madeVars[$return->expr->name];
            }
            if ($new !== null) {
                return ['made' => ltrim($new->class->toString(), '\\'), 'line' => $new->getStartLine()];
            }
        }
        return null;
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $children = $signs->childrenOf($records);
        foreach ($this->contracts as $contract => $methods) {
            if (!isset($byName[$contract]) || count(array_unique($methods)) < 2) {
                continue; // every method must give a different kind
            }
            $makers = [];
            for ($queue = [$contract], $seen = [$contract => true]; $queue;) {
                $name = array_pop($queue);
                foreach ($children[$name] ?? [] as $child) {
                    if (isset($seen[$child])) {
                        continue;
                    }
                    $seen[$child] = true;
                    $queue[] = $child;
                    if (!isset($byName[$child]) || ($records[$byName[$child]]['kind'] ?? null) !== 'class') {
                        continue;
                    }
                    $made = array_filter($this->makers[$child] ?? [], fn (array $one, string $method) => isset($methods[$method]),
                        ARRAY_FILTER_USE_BOTH);
                    if (count($made) >= 2 && count(array_unique(array_column($made, 'made'))) >= 2) {
                        $makers[$child] = $made;
                    }
                }
            }
            if (count($makers) < 2) {
                continue;
            }
            $seenMade = [];
            foreach ($makers as $made) {
                foreach (array_column($made, 'made') as $madeClass) {
                    if (isset($seenMade[$madeClass])) {
                        continue 3; // each implementation makes its own classes
                    }
                    $seenMade[$madeClass] = true;
                }
            }
            $line = PHP_INT_MAX;
            foreach ($makers as $made) {
                foreach ($made as $one) {
                    $line = min($line, $one['line']);
                }
            }
            $records[$byName[$contract]]['groups'][] = [
                'kind' => 'abstract_factory', 'name' => strtr($contract, '\\', '.'), 'file' => $records[$byName[$contract]]['file'],
                'line' => $line, 'parts' => [$contract, ...array_keys($makers)],
            ];
        }
    }
}

return new AbstractFactorySign();
