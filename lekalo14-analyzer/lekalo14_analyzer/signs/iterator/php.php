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
        $signs->joinSingleClass($records, $this->single, 'iterator');
    }
}

return new IteratorSign();
