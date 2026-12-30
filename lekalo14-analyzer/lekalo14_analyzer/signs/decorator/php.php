<?php
// Decorator: a class implements the contract of the object it keeps and always passes the same call on to it.
class DecoratorSign
{
    private const WAY = 'pass';
    /** class => [name, type it wraps, file, line, methods passed on] */
    private array $single = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        foreach ($signs->classes() as $class) {
            $name = $class->namespacedName->toString();
            foreach ($signs->wrapperForwards($class) as $type => $calls) {
                if (!$signs->oneWrapperSide($calls)) {
                    continue; // a node with two sides, not a wrapper
                }
                // a class with one method that always passes the call on only adds something of its own
                if ($signs->wrapperWay($calls) !== self::WAY) {
                    continue;
                }
                $this->single[$name] ??= [$name, $type, $file, $calls[0][0]->getStartLine(), array_unique(array_column($calls, 2))];
            }
        }
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $signs->joinOneClass($records, $this->single, 'decorator');
    }
}

return new DecoratorSign();
