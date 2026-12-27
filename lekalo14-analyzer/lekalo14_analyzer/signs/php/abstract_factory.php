<?php
// Abstract factory: a contract of this project with two or more abstract methods giving
// different kinds of objects, and at least two implementations that make and give them.
use PhpParser\Node;

class AbstractFactorySign
{
    /** contract => [method => class return type] */
    private array $contracts = [];
    /** making interface => [method => class return type], one method is enough here */
    private array $making = [];
    /** class => [method => ['made' => class, 'line' => int]] */
    private array $makers = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classLikes() as $class) {
            $name = $class->namespacedName->toString();
            if ($class instanceof Node\Stmt\Class_) {
                // an abstract parent makes too: a concrete factory inherits its methods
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
            $isContract = $class instanceof Node\Stmt\Interface_
                || ($class instanceof Node\Stmt\Class_ && $class->isAbstract());
            if (!$isContract) {
                continue;
            }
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
            if ($every && $methods !== []) {
                $this->making[$name] = $methods;
            }
            if ($every && count($methods) >= 2 && count(array_unique($methods)) >= 2) {
                $this->contracts[$name] = $methods;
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
        $singleSets = [];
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
            $singleSets[] = array_keys($makers);
        }
        $this->joinSplit($signs, $records, $byName, $singleSets);
    }

    /** The makers of a class and of its parents, the nearest definition of a method first. */
    private function collectMakers(string $class, array $records, array $byName, array &$seen, array &$out): void
    {
        if (isset($seen[$class])) {
            return;
        }
        $seen[$class] = true;
        foreach ($this->makers[$class] ?? [] as $method => $made) {
            $out[$method] ??= $made;
        }
        foreach ([...($records[$byName[$class]]['ext'] ?? []), ...($records[$byName[$class]]['impl'] ?? [])] as $parent) {
            if (isset($byName[$parent])) {
                $this->collectMakers($parent, $records, $byName, $seen, $out);
            }
        }
    }

    /**
     * The split contract: two or more making interfaces, the same concrete factories answering for
     * at least two of them, each making a new object, and at least two kinds made differently.
     */
    private function joinSplit(PhpSigns $signs, array &$records, array $byName, array $singleSets): void
    {
        $making = [];
        foreach ($this->making as $name => $methods) {
            if (!isset($byName[$name]) || !in_array($records[$byName[$name]]['kind'] ?? null, ['interface', 'abstract'], true)) {
                continue;
            }
            if ($methods === [] || array_filter(array_values($methods), fn (string $type) => !isset($byName[$type]))) {
                continue; // every method must give a class or interface of this project
            }
            $making[$name] = $methods;
        }
        if ($making === []) {
            return;
        }
        $capable = []; // factory => [making interface => [method => made]]
        foreach ($records as $one) {
            if (($one['kind'] ?? null) !== 'class') {
                continue;
            }
            $seen = $effective = [];
            $this->collectMakers($one['name'], $records, $byName, $seen, $effective);
            if ($effective === []) {
                continue;
            }
            $above = array_flip($signs->above($records, $byName, $one['name']));
            $cap = [];
            foreach ($making as $interface => $methods) {
                if (!isset($above[$interface])) {
                    continue;
                }
                $made = array_filter($effective, fn (array $ignored, string $method) => isset($methods[$method]), ARRAY_FILTER_USE_BOTH);
                if ($made !== []) {
                    $cap[$interface] = $made;
                }
            }
            if (count($cap) < 2) {
                continue;
            }
            $madeClasses = $kinds = [];
            foreach ($cap as $interface => $made) {
                foreach ($made as $method => $oneMade) {
                    $madeClasses[] = $oneMade['made'];
                    $kinds[] = $making[$interface][$method];
                }
            }
            if (count(array_unique($madeClasses)) < 2 || count(array_unique($kinds)) < 2) {
                continue;
            }
            $capable[$one['name']] = $cap;
        }
        $remaining = array_keys($capable);
        sort($remaining, SORT_STRING);
        while ($remaining !== []) {
            $pair = null;
            foreach ($remaining as $i => $first) {
                foreach (array_slice($remaining, $i + 1) as $second) {
                    $shared = count(array_intersect(array_keys($capable[$first]), array_keys($capable[$second])));
                    if ($shared >= 2 && ($pair === null || $shared > $pair[2])) {
                        $pair = [$first, $second, $shared];
                    }
                }
            }
            if ($pair === null) {
                return;
            }
            $group = [$pair[0], $pair[1]];
            do {
                $changed = false;
                foreach ($remaining as $candidate) {
                    if (in_array($candidate, $group, true)) {
                        continue;
                    }
                    $shares = true;
                    foreach ($group as $member) {
                        if (count(array_intersect(array_keys($capable[$candidate]), array_keys($capable[$member]))) < 2) {
                            $shares = false;
                            break;
                        }
                    }
                    if ($shares) {
                        $group[] = $candidate;
                        $changed = true;
                    }
                }
            } while ($changed);
            $remaining = array_values(array_diff($remaining, $group));
            sort($group, SORT_STRING);
            // at least two kinds differ between the factories
            $byKind = [];
            $line = PHP_INT_MAX;
            foreach ($group as $factory) {
                foreach ($capable[$factory] as $interface => $made) {
                    foreach ($made as $method => $oneMade) {
                        $byKind[$making[$interface][$method]][$factory][$oneMade['made']] = true;
                        $line = min($line, $oneMade['line']);
                    }
                }
            }
            $differing = 0;
            foreach ($byKind as $factories) {
                $sets = [];
                foreach ($factories as $madeSet) {
                    $names = array_keys($madeSet);
                    sort($names, SORT_STRING);
                    $sets[] = implode("\0", $names);
                }
                if (count($factories) >= 2 && count(array_unique($sets)) >= 2) {
                    $differing++;
                }
            }
            if ($differing < 2) {
                continue;
            }
            $isSingle = false;
            foreach ($singleSets as $set) {
                $sorted = $set;
                sort($sorted, SORT_STRING);
                if ($sorted === $group) {
                    $isSingle = true;
                    break;
                }
            }
            if ($isSingle) {
                continue; // a single interface already gives this find
            }
            $names = array_keys($making);
            sort($names, SORT_STRING);
            $naming = null;
            $best = -1;
            foreach ($names as $interface) {
                $count = count(array_filter($group, fn (string $factory) => isset($capable[$factory][$interface])));
                if ($count > $best) {
                    $best = $count;
                    $naming = $interface;
                }
            }
            if ($naming === null || !isset($byName[$naming])) {
                continue;
            }
            $records[$byName[$naming]]['groups'][] = [
                'kind' => 'abstract_factory', 'name' => strtr($naming, '\\', '.'), 'file' => $records[$byName[$naming]]['file'],
                'line' => $line, 'parts' => [$naming, ...$group],
            ];
        }
    }
}

return new AbstractFactorySign();
