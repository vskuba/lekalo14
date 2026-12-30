<?php
// Strategy of Symfony: the container gives one tag to every class of a type and hands them all to one class. The type and
// the loop may live in a library, the tag is always in the project:
//   _instanceof:                              #[AutoconfigureTag('shop.price')]
//     App\PriceInterface:                     interface PriceInterface
//       tags: [ 'shop.price' ]
// One of them is chosen: the classes answer supports(), or other code names the one it wants, PriceOfDay::class.
// Classes that all run, such as listeners, show neither and are no strategy.
use PhpParser\Node;

class StrategySign
{
    /** class => [file, parents, asked whether it fits, abstract] */
    private array $classes = [];
    /** class => files that name it by ::class */
    private array $named = [];
    /** type => [file, line] of its tag */
    private array $tagged = [];
    /** tag => type */
    private array $tags = [];
    /** loops over parts: [type of the parts, file, line, class with the loop] */
    private array $loops = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        foreach ($signs->classLikes() as $class) {
            $name = $class->namespacedName->toString();
            $parents = array_map(fn (Node\Name $one) => $one->toString(), [...($class->implements ?? []),
                ...(is_array($class->extends ?? null) ? $class->extends : array_filter([$class->extends ?? null]))]);
            $asked = (bool) array_filter($class->getMethods(), fn ($one) => preg_match('~^supports?($|[A-Z])~', $one->name->toString()) && $one->stmts !== null);
            $plain = $class instanceof Node\Stmt\Class_ && !$class->isAbstract();
            $this->classes[$name] = [$file, $parents, $asked, !$plain, $class->getStartLine()];
            foreach ($class->attrGroups as $group) {
                foreach ($group->attrs as $mark) {
                    if ($mark->name->toString() === 'Symfony\Component\DependencyInjection\Attribute\AutoconfigureTag') {
                        $given = $mark->args[0]->value ?? null;
                        $this->tagged[$name] = [$file, $class->getStartLine()];
                        $this->tags[$given instanceof Node\Scalar\String_ ? $given->value : $name] = $name;
                    }
                }
            }
        }
        foreach ($signs->classes() as $class) {
            $types = $signs->partTypes($class, $signs->names());
            if (!$types) {
                continue;
            }
            $owner = $class->namespacedName->toString();
            foreach ($class->getMethods() as $method) {
                $copies = $signs->copiesOfProperties($method);
                foreach ($signs->finder()->findInstanceOf($method->stmts ?? [], Node\Stmt\Foreach_::class) as $loop) {
                    $property = $signs->propertyIn($loop->expr) ?? $copies[$signs->variable($loop->expr)] ?? null;
                    $part = $signs->variable($loop->valueVar);
                    if ($part !== null && isset($types[$property]) && $signs->loopKind($loop, $part) === 'pick') {
                        $this->loops[] = [$types[$property], $file, $loop->getStartLine(), $owner];
                    }
                }
            }
        }
        foreach ($signs->finder()->findInstanceOf($ast, Node\Expr\ClassConstFetch::class) as $one) {
            if ($one->class instanceof Node\Name && $one->name instanceof Node\Identifier && $one->name->toString() === 'class') {
                $this->named[$one->class->toString()][$file] = true;
            }
        }
    }

    /** Give the class with the loop its group: the classes that implement the type of the parts, at least three. */
    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = $children = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
            foreach ([...($one['ext'] ?? []), ...($one['impl'] ?? [])] as $parent) {
                $children[$parent][] = $one['name'];
            }
        }
        foreach ($this->loops as [$type, $file, $line, $owner]) {
            $typeKind = $records[$byName[$type] ?? -1]['kind'] ?? null;
            if (!in_array($typeKind, ['interface', 'abstract'], true)) {
                continue; // a list of plain objects holds data, not parts
            }
            $parts = [];
            for ($queue = [$type], $seen = []; $queue;) {
                $name = array_pop($queue);
                if (isset($seen[$name])) {
                    continue;
                }
                $seen[$name] = true;
                if ($records[$byName[$name]]['kind'] === 'class' && $name !== $owner) {
                    $parts[] = $name;
                }
                array_push($queue, ...($children[$name] ?? []));
            }
            // an owner of the same type is a composite, it does not choose
            if (count($parts) >= 3 && !isset($seen[$owner])) {
                sort($parts);
                $records[$byName[$owner]]['groups'][] = ['kind' => 'strategy', 'name' => strtr($type, '\\', '.'),
                    'file' => $file, 'line' => $line, 'parts' => $parts];
            }
        }
    }

    public function settle(PhpSigns $signs, array &$records): void
    {
        $byName = array_flip(array_column($records, 'name'));
        $takers = [];
        foreach ($signs->configs() as $file => $text) {
            $this->readTags($file, $text);
            $takers += $this->takersIn($text);
        }
        $known = [];
        foreach ($records as $one) {
            foreach ($one['groups'] ?? [] as $group) {
                $known[$group['name']] = true;
            }
        }
        ksort($this->tagged);
        foreach ($this->tagged as $type => [$file, $line]) {
            $parts = $chosen = [];
            foreach ($this->classes as $name => [$home, , , $abstract]) {
                if ($abstract || !isset($byName[$name]) || !$this->isA($name, $type)) {
                    continue;
                }
                $parts[] = $name;
                if ($this->isAsked($name) || array_diff_key($this->named[$name] ?? [], [$home => true])) {
                    $chosen[] = $name;
                }
            }
            if (count($chosen) < 3 || isset($known[strtr($type, '\\', '.')])) {
                continue;
            }
            $taker = $takers[array_search($type, $this->tags, true)] ?? null;
            if ($taker !== null && isset($this->classes[$taker])) {
                [$file, $line] = [$this->classes[$taker][0], $this->classes[$taker][4]];
            }
            sort($parts);
            $records[$byName[$parts[0]]]['groups'][] = ['kind' => 'strategy', 'name' => strtr($type, '\\', '.'), 'file' => $file, 'line' => $line, 'parts' => $parts];
        }
    }

    /** The types of `_instanceof` with their tags; only the lines are read, a project may live without a reader of YAML. */
    private function readTags(string $file, string $text): void
    {
        $inside = $type = null;
        foreach (explode("\n", $text) as $i => $line) {
            if (trim($line) === '' || ltrim($line)[0] === '#') {
                continue;
            }
            $depth = strspn($line, ' ');
            if ($inside !== null && $depth <= $inside) {
                $inside = $type = null;
            }
            if (preg_match('~^\s*_instanceof:\s*$~', $line)) {
                $inside = $depth;
            } elseif ($inside !== null && preg_match('~^\s*[\'"]?\\\\?([A-Z]\w*(?:\\\\\w+)+)[\'"]?:~', $line, $found)) {
                $type = [$found[1], $i + 1];
            } elseif ($type !== null && preg_match('~(?:tags:\s*\[|^\s*-)\s*(?:\{\s*name:\s*)?[\'"]?([\w.\\\\-]+)~', $line, $found)) {
                $this->tagged[$type[0]] ??= [$file, $type[1]];
                $this->tags[$found[1]] ??= $type[0];
            }
        }
    }

    /** tag => the class that gets everything with the tag */
    private function takersIn(string $text): array
    {
        $takers = [];
        $class = null;
        foreach (explode("\n", $text) as $line) {
            if (preg_match('~^\s*[\'"]?\\\\?([A-Z]\w*(?:\\\\\w+)+)[\'"]?:~', $line, $found) || preg_match('~^\s*class:\s*[\'"]?\\\\?([\w\\\\]+)~', $line, $found)) {
                $class = $found[1];
            } elseif ($class !== null && preg_match('~!tagged(?:_iterator|_locator)?\s+(?:\{\s*tag:\s*)?[\'"]?([\w.\\\\-]+)~', $line, $found)) {
                $takers[$found[1]] ??= $class;
            }
        }

        return $takers;
    }

    private function isA(string $name, string $type, array $seen = []): bool
    {
        foreach ($this->classes[$name][1] ?? [] as $parent) {
            if ($parent === $type || (!isset($seen[$parent]) && $this->isA($parent, $type, $seen + [$parent => true]))) {
                return true;
            }
        }

        return false;
    }

    /** supports() of the class or of its parents in this project */
    private function isAsked(string $name, array $seen = []): bool
    {
        if ($this->classes[$name][2] ?? false) {
            return true;
        }
        foreach ($this->classes[$name][1] ?? [] as $parent) {
            if (!isset($seen[$parent]) && $this->isAsked($parent, $seen + [$parent => true])) {
                return true;
            }
        }

        return false;
    }
}

return new StrategySign();
