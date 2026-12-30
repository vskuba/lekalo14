<?php
// Composite: a class goes over a list of objects of its own interface and calls the same method on each.
use PhpParser\Node;

class CompositeSign
{
    /** class => [name, type of the parts, file, line] */
    private array $single = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classes() as $class) {
            $name = $class->namespacedName->toString();
            $lists = $signs->partTypes($class, $signs->names());
            foreach ($class->getMethods() as $method) {
                $own = $method->name->toString();
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Foreach_::class) as $loop) {
                    $property = $signs->propertyIn($loop->expr);
                    $part = $signs->variable($loop->valueVar);
                    if (isset($lists[$property]) && $part !== null && $finder->findFirst($loop->stmts,
                        fn (Node $n) => $n instanceof Node\Expr\MethodCall && $signs->variable($n->var) === $part
                            && $n->name instanceof Node\Identifier && $n->name->toString() === $own)) {
                        $this->single[$name] ??= [$name, $lists[$property], $file, $loop->getStartLine()];
                    }
                }
            }
        }
    }

    /** One group for all classes that go over the same type. */
    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $groups = [];
        foreach ($this->single as [$name, $type, $file, $line]) {
            if (!isset($byName[$name])) {
                continue;
            }
            if (!in_array($type, $signs->above($records, $byName, $name), true)) {
                continue;
            }
            $groups[$type][] = [$type, $name, $file, $line];
        }
        foreach ($groups as $all) {
            [$type, $name, $file, $line] = $all[0];
            $parts = array_column($all, 1);
            sort($parts);
            $records[$byName[$name]]['groups'][] = ['kind' => 'composite', 'name' => strtr($type, '\\', '.'),
                'file' => $file, 'line' => $line, 'parts' => $parts];
        }
    }
}

return new CompositeSign();
