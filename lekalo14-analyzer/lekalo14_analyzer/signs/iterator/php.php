<?php
// Iterator: a class implements Iterator or IteratorAggregate.
class IteratorSign
{
    /** class => [name, file, line] */
    private array $single = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        foreach ($signs->classes() as $class) {
            foreach ($class->implements as $one) {
                if (in_array($one->toString(), ['Iterator', 'IteratorAggregate'], true)) {
                    $name = $class->namespacedName->toString();
                    $this->single[$name] ??= [$name, $file, $class->getStartLine()];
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
        foreach ($this->single as [$name, $file, $line]) {
            if (!isset($byName[$name])) {
                continue;
            }
            $records[$byName[$name]]['groups'][] = ['kind' => 'iterator', 'name' => strtr($name, '\\', '.'),
                'file' => $file, 'line' => $line, 'parts' => [$name]];
        }
    }
}

return new IteratorSign();
