<?php
// Pipes and Filters: a loop hands the work of each part on to the next: $x = $part->change($x).
use PhpParser\Node;

class PipesAndFiltersSign
{
    /** loops over parts: [type of the parts, file, line, class with the loop] */
    private array $loops = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classes() as $class) {
            $types = $signs->partTypes($class, $signs->names());
            if (!$types) {
                continue;
            }
            $owner = $class->namespacedName->toString();
            foreach ($class->getMethods() as $method) {
                $copies = $signs->copiesOfProperties($method);
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Foreach_::class) as $loop) {
                    $property = $signs->propertyIn($loop->expr) ?? $copies[$signs->variable($loop->expr)] ?? null;
                    $part = $signs->variable($loop->valueVar);
                    if ($part !== null && isset($types[$property]) && $signs->loopKind($loop, $part) === 'flow') {
                        $this->loops[] = [$types[$property], $file, $loop->getStartLine(), $owner];
                    }
                }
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
            // an owner of the same type is a composite, it does not change the work
            if (count($parts) >= 3 && !isset($seen[$owner])) {
                sort($parts);
                $records[$byName[$owner]]['groups'][] = ['kind' => 'pipes_and_filters', 'name' => strtr($type, '\\', '.'),
                    'file' => $file, 'line' => $line, 'parts' => $parts];
            }
        }
    }
}

return new PipesAndFiltersSign();
