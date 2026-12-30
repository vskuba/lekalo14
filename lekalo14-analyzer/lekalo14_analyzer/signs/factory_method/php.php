<?php
// Factory Method: a method the parent has and calls itself, and three or more children create the object in.
use PhpParser\Node;

class FactoryMethodSign
{
    /** Class => method => [line where the class calls it on itself, whether it only returns new objects] */
    private array $methods = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        $finder = $signs->finder();
        foreach ($signs->classes() as $class) {
            $found = [];
            foreach ($class->getMethods() as $method) {
                $found[$method->name->toString()]['creates'] = $signs->onlyCreates($method);
                foreach ($finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                    if ($signs->variable($call->var) === 'this' && $call->name instanceof Node\Identifier) {
                        $found[$call->name->toString()]['called'] ??= $call->getStartLine();
                    }
                }
            }
            $this->methods[$class->namespacedName->toString()] = $found;
        }
    }

    /** A method the parent has and calls itself, and three or more children create the object in. */
    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $children = [];
        foreach ($this->methods as $class => $methods) {
            if (!isset($byName[$class])) {
                continue;
            }
            foreach (array_keys(array_filter($methods, fn (array $one) => $one['creates'] ?? false)) as $method) {
                for ($parent = $records[$byName[$class]]['ext'][0] ?? null, $seen = []; isset($byName[$parent ?? '']) && !isset($seen[$parent]); $parent = $records[$byName[$parent]]['ext'][0] ?? null) {
                    $seen[$parent] = true;
                    if (isset($this->methods[$parent][$method]['called'], $this->methods[$parent][$method]['creates'])) {
                        $children[$parent][$method][] = $class;
                    }
                }
            }
        }
        foreach ($children as $parent => $methods) {
            foreach ($methods as $method => $parts) {
                if (count($parts) >= 3) {
                    sort($parts);
                    $one = &$records[$byName[$parent]];
                    $one['groups'][] = ['kind' => 'factory_method', 'name' => strtr($parent, '\\', '.').'::'.$method, 'file' => $one['file'],
                        'line' => $this->methods[$parent][$method]['called'], 'parts' => $parts];
                    unset($one);
                }
            }
        }
    }
}

return new FactoryMethodSign();
