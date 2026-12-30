<?php
// Singleton: a closed constructor and one object kept in a static property.
use PhpParser\Node;

class SingletonSign
{
    /** class => [name, file, line] */
    private array $single = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classes() as $class) {
            $name = $class->namespacedName->toString();
            $create = $class->getMethod('__construct');
            if (!$create || $create->isPublic()) {
                continue;
            }
            foreach ($class->getMethods() as $method) {
                $kept = $method->isStatic() ? $finder->findFirst($method->stmts ?? [], fn (Node $n) => ($n instanceof Node\Expr\Assign || $n instanceof Node\Expr\AssignOp\Coalesce)
                    && $n->var instanceof Node\Expr\StaticPropertyFetch && $n->expr instanceof Node\Expr\New_ && $n->expr->class instanceof Node\Name
                    && in_array($n->expr->class->toString(), ['self', 'static', $name], true)) : null;
                if ($kept) {
                    $this->single[$name] ??= [$name, $file, $kept->getStartLine()];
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
            $records[$byName[$name]]['groups'][] = ['kind' => 'singleton', 'name' => strtr($name, '\\', '.'),
                'file' => $file, 'line' => $line, 'parts' => [$name]];
        }
    }
}

return new SingletonSign();
