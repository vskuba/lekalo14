<?php
// Proxy: a class implements the contract of the object it keeps and decides about the call to it: it refuses, returns a kept answer,
// or creates the object when it is first needed.
class ProxySign
{
    private const WAY = 'decide';
    /** class => [name, type it wraps, file, line, methods passed on] */
    private array $single = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        foreach ($signs->classes() as $class) {
            $name = $class->namespacedName->toString();
            foreach ($signs->wrapperForwards($class) as $type => $calls) {
                if (count(array_unique(array_column($calls, 3))) > 1) {
                    continue; // a node with two sides, not a wrapper
                }
                $ways = array_unique(array_column($calls, 1));
                sort($ways);
                if ((in_array('pass', $ways, true) ? 'pass' : $ways[0]) !== self::WAY) {
                    continue;
                }
                $this->single[$name] ??= [$name, $type, $file, $calls[0][0]->getStartLine(), array_unique(array_column($calls, 2))];
            }
        }
    }

    /** One group for all classes that wrap the same type; a class alone is a group too. */
    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $groups = [];
        foreach ($this->single as [$name, $type, $file, $line, $same]) {
            if (!isset($byName[$name])) {
                continue;
            }
            $above = $signs->above($records, $byName, $name);
            if ($type !== null && !in_array($type, $above, true)) {
                continue; // it only uses an object with a method of the same name
            }
            // a wrapper passes on at least half of what the type can do; one shared name is a question to a parent in a tree
            $can = array_filter(array_keys($records[$byName[$type ?? ''] ?? -1]['methods'] ?? []), fn (string $one) => !str_starts_with($one, '__'));
            if ($same && 2 * count(array_intersect($same, $can)) < count($can)) {
                continue;
            }
            $groups[$type ?? $name][] = [$type ?? $name, $name, $file, $line];
        }
        foreach ($groups as $all) {
            [$type, $name, $file, $line] = $all[0];
            $parts = array_column($all, 1);
            sort($parts);
            $records[$byName[$name]]['groups'][] = ['kind' => 'proxy', 'name' => strtr($type, '\\', '.'), 'file' => $file,
                'line' => $line, 'parts' => $parts];
        }
    }
}

return new ProxySign();
