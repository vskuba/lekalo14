<?php
// How design patterns look in the words of PHP: read() takes one file, join() sees all classes, settle() sees all groups.
use PhpParser\Node;
use PhpParser\NodeFinder;

class PhpSigns
{
    /** Class => field => [base type, item type, is a collection] */
    private array $fields = [];
    private NodeFinder $finder;
    /** @var object[] The signs of the folders signs/<pattern>/php.php, in folder order */
    private array $signs = [];
    /** The classes of the file being read, and the imported names of its file. */
    private array $currentClasses = [];
    private array $currentClassLikes = [];
    private array $currentNames = [];
    /** @var array<string, string>|null */
    private ?array $configs = null;

    public function __construct(private string $root = '')
    {
        $this->finder = new NodeFinder();
        $paths = glob(__DIR__.'/signs/*/php.php') ?: [];
        sort($paths);
        foreach ($paths as $path) {
            $sign = require $path;
            if (is_object($sign) && method_exists($sign, 'read') && method_exists($sign, 'join')) {
                $this->signs[] = $sign;
            }
        }
    }

    /** The node finder shared with the signs. */
    public function finder(): NodeFinder
    {
        return $this->finder;
    }

    /** The settings of the project, where a framework learns of the classes: file => text */
    public function configs(): array
    {
        if ($this->configs === null) {
            $this->configs = [];
            foreach (array_filter(["$this->root/config", "$this->root/src/Resources/config"], 'is_dir') as $folder) {
                foreach (new RecursiveIteratorIterator(new RecursiveDirectoryIterator($folder, FilesystemIterator::SKIP_DOTS)) as $one) {
                    if (preg_match('~\.ya?ml$~', $one->getPathname())) {
                        $this->configs[substr($one->getPathname(), strlen($this->root) + 1)] = file_get_contents($one->getPathname());
                    }
                }
            }
            ksort($this->configs);
        }

        return $this->configs;
    }

    /** Full names of the attributes and of the annotations in the comment: #[Route('/')] and @Route("/") */
    public function marksOf(Node\Stmt\ClassLike|Node\Stmt\ClassMethod $node): array
    {
        $marks = [];
        foreach ($node->attrGroups as $group) {
            foreach ($group->attrs as $one) {
                $marks[] = $one->name->toString();
            }
        }
        preg_match_all('~^[\s/*]*@([A-Za-z_][\w\\\\]*)~m', $node->getDocComment()?->getText() ?? '', $found);
        foreach ($found[1] as $name) {
            $marks[] = $this->fullName($name, $this->currentNames, '');
        }

        return $marks;
    }

    /** The fields of one class, with their types. */
    public function fieldsOf(string $class): array
    {
        return $this->fields[$class] ?? [];
    }

    /** The classes of the file being read. */
    public function classes(): array
    {
        return $this->currentClasses;
    }

    /** Every class, interface and trait of the file being read. */
    public function classLikes(): array
    {
        return $this->currentClassLikes;
    }

    /** The imported names of the file being read. */
    public function names(): array
    {
        return $this->currentNames;
    }

    /** The loops of a file over parts whose type the comment of the property names. */
    public function read(array $ast, string $file): void
    {
        $names = $this->importedNames($ast);
        $this->currentNames = $names;
        $classLikes = array_values(array_filter($this->finder->findInstanceOf($ast, Node\Stmt\ClassLike::class),
            fn (Node\Stmt\ClassLike $class) => isset($class->namespacedName)));
        $this->currentClassLikes = $classLikes;
        $classes = array_values(array_filter($classLikes, fn (Node\Stmt\ClassLike $class) => $class instanceof Node\Stmt\Class_));
        $this->currentClasses = $classes;
        foreach ([0, 1] as $_) { // a second look lets a field name a class declared later in the file
            foreach ($classes as $class) {
                $this->fields[$class->namespacedName->toString()] = $this->fieldTypes($class, $names);
            }
        }
        foreach ($this->signs as $sign) {
            $sign->read($this, $ast, $file);
        }
    }

    /** Property => [base type, item type, is a collection], from declarations, comments and assignments. */
    public function fieldTypes(Node\Stmt\Class_ $class, array $names): array
    {
        $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
        $fields = [];
        $builtin = ['array', 'iterable', 'list', 'mixed', 'object', 'string', 'int', 'bool', 'float', 'callable',
            'null', 'void', 'self', 'static', 'true', 'false'];
        $add = function (string $name, ?string $base, ?string $item, bool $coll) use (&$fields): void {
            if ($base !== null || $item !== null || $coll) {
                $old = $fields[$name] ?? [null, null, false];
                $fields[$name] = [$old[0] ?? $base, $old[1] ?? $item, $old[2] || $coll];
            }
        };
        foreach ($class->getProperties() as $property) {
            $name = $property->props[0]->name->toString();
            $base = $item = null;
            $coll = false;
            $type = $property->type;
            while ($type instanceof Node\NullableType) {
                $type = $type->type;
            }
            if ($type instanceof Node\Name) {
                $base = $type->toString();
            } elseif ($type instanceof Node\Identifier && in_array(strtolower($type->toString()), ['array', 'iterable'], true)) {
                $coll = true;
            }
            if ($property->props[0]->default instanceof Node\Expr\Array_) {
                $coll = true;
            }
            $comment = $property->getDocComment()?->getText() ?? '';
            $list = $this->typeInComment($comment, '@var');
            if ($list !== null) {
                $item = $this->fullName($list, $names, $space);
                $coll = true;
            } else {
                $direct = $this->directTypeInComment($comment, '@var');
                if ($direct !== null && in_array(strtolower($direct), ['array', 'iterable', 'list'], true)) {
                    $coll = true;
                } elseif ($direct !== null && !in_array(strtolower($direct), $builtin, true)) {
                    $base = $this->fullName($direct, $names, $space);
                }
            }
            $add($name, $base, $item, $coll);
        }
        $create = $class->getMethod('__construct');
        foreach ($create->params ?? [] as $param) {
            if (!$param->flags) {
                continue;
            }
            $name = $this->variable($param->var);
            if ($name === null || isset($fields[$name])) {
                continue;
            }
            $base = $item = null;
            $coll = false;
            $type = $param->type;
            while ($type instanceof Node\NullableType) {
                $type = $type->type;
            }
            if ($type instanceof Node\Name) {
                $base = $type->toString();
            } elseif ($type instanceof Node\Identifier && in_array(strtolower($type->toString()), ['array', 'iterable'], true)) {
                $coll = true;
            }
            $comment = $param->getDocComment()?->getText() ?? '';
            $list = $this->typeInComment($comment, '@var');
            if ($list !== null) {
                $item = $this->fullName($list, $names, $space);
                $coll = true;
            } else {
                $direct = $this->directTypeInComment($comment, '@var')
                    ?? $this->directTypeInComment($create->getDocComment()?->getText() ?? '', '@param', $name);
                if ($direct !== null && in_array(strtolower($direct), ['array', 'iterable', 'list'], true)) {
                    $coll = true;
                } elseif ($direct !== null && !in_array(strtolower($direct), $builtin, true)) {
                    $base = $this->fullName($direct, $names, $space);
                }
            }
            $add($name, $base, $item, $coll);
        }
        foreach ($class->getMethods() as $method) {
            $local = $this->methodParamTypes($method, $names, $space);
            foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
                $prop = $this->propertyIn($assign->var);
                if ($prop !== null) {
                    [$base, $item, $coll] = $this->valueType($assign->expr, $class->namespacedName->toString(), $method, $names, $fields, $local, $space);
                    $add($prop, $base, $item, $coll);
                } elseif ($assign->var instanceof Node\Expr\ArrayDimFetch && $this->propertyIn($assign->var->var) !== null) {
                    $prop = $this->propertyIn($assign->var->var);
                    [$base, $item, $coll] = $this->valueType($assign->expr, $class->namespacedName->toString(), $method, $names, $fields, $local, $space);
                    if ($base !== null) {
                        $add($prop, null, $base, true);
                    }
                }
            }
        }

        return $fields;
    }

    /** The type of an expression, as far as a field, parameter or new object tells it. */
    public function valueType(Node $expr, string $class, ?Node\Stmt\ClassMethod $method, array $names, array $fields, array $local, string $space): array
    {
        if ($expr instanceof Node\Expr\Array_) {
            return [null, null, true];
        }
        if ($expr instanceof Node\Expr\FuncCall && $expr->name instanceof Node\Name && strtolower($expr->name->toString()) === 'array') {
            return [null, null, true];
        }
        if ($expr instanceof Node\Expr\New_ && $expr->class instanceof Node\Name) {
            $raw = $expr->class->toString();
            if (in_array(strtolower($raw), ['self', 'static'], true)) {
                return [$class, null, false];
            }
            return [$raw, null, false];
        }
        if ($expr instanceof Node\Expr\Clone_) {
            $info = $this->valueType($expr->expr, $class, $method, $names, $fields, $local, $space);
            return $info[0] || $info[1] ? $info : [null, null, false];
        }
        if ($expr instanceof Node\Expr\Variable) {
            $name = $this->variable($expr);
            if ($name === 'this') {
                return [$class, null, false];
            }
            if ($name !== null && isset($local[$name])) {
                return [$local[$name], null, false];
            }
            return [null, null, false];
        }
        if ($expr instanceof Node\Expr\PropertyFetch) {
            $prop = $this->propertyIn($expr);
            if ($prop !== null && isset($fields[$prop])) {
                return $fields[$prop];
            }
            if ($expr->name instanceof Node\Identifier) {
                $base = $this->valueType($expr->var, $class, $method, $names, $fields, $local, $space);
                if ($base[0] && isset($this->fields[$base[0]][$expr->name->toString()])) {
                    return $this->fields[$base[0]][$expr->name->toString()];
                }
            }
            return [null, null, false];
        }
        if ($expr instanceof Node\Expr\ArrayDimFetch) {
            $info = $this->valueType($expr->var, $class, $method, $names, $fields, $local, $space);
            if ($info[1]) {
                return [$info[1], null, false];
            }
            if ($info[0]) {
                return [$info[0], null, false];
            }
            return [null, null, false];
        }
        if ($expr instanceof Node\Expr\MethodCall && $expr->name instanceof Node\Identifier
            && in_array(strtolower($expr->name->toString()), ['get', 'first', 'last', 'pop', 'shift', 'find'], true)) {
            $info = $this->valueType($expr->var, $class, $method, $names, $fields, $local, $space);
            if ($info[1]) {
                return [$info[1], null, false];
            }
            if ($info[0]) {
                return [$info[0], null, false];
            }
        }

        return [null, null, false];
    }

    /** The class of every parameter that has a type in its declaration or in the method comment. */
    public function methodParamTypes(Node\Stmt\ClassMethod $method, array $names, string $space): array
    {
        $found = [];
        $comment = $method->getDocComment()?->getText() ?? '';
        $builtin = ['array', 'iterable', 'list', 'mixed', 'object', 'string', 'int', 'bool', 'float', 'callable',
            'null', 'void', 'self', 'static', 'true', 'false'];
        foreach ($method->params as $param) {
            $name = $this->variable($param->var);
            if ($name === null) {
                continue;
            }
            $type = $param->type;
            while ($type instanceof Node\NullableType) {
                $type = $type->type;
            }
            if ($type instanceof Node\Name) {
                $found[$name] = $type->toString();
            } else {
                $raw = $this->directTypeInComment($comment, '@param', $name);
                if ($raw !== null && !in_array(strtolower($raw), $builtin, true)) {
                    $found[$name] = $this->fullName($raw, $names, $space);
                }
            }
        }

        return $found;
    }

    /** The type of every parameter, including builtin, callable and types from the method comment. */
    public function parameterTypes(Node\Stmt\ClassMethod $method, array $names, string $space): array
    {
        $found = [];
        $comment = $method->getDocComment()?->getText() ?? '';
        $builtin = ['array', 'iterable', 'list', 'mixed', 'object', 'string', 'int', 'bool', 'float', 'callable',
            'null', 'void', 'self', 'static', 'true', 'false'];
        foreach ($method->params as $param) {
            $name = $this->variable($param->var);
            if ($name === null) {
                continue;
            }
            $found[$name] = null;
            $type = $param->type;
            while ($type instanceof Node\NullableType) {
                $type = $type->type;
            }
            if ($type instanceof Node\UnionType) {
                foreach ($type->types as $one) {
                    if ($one instanceof Node\Name) {
                        $found[$name] = $one->toString();
                        break;
                    }
                    if ($one instanceof Node\Identifier) {
                        $found[$name] = strtolower($one->toString());
                        break;
                    }
                }
            } elseif ($type instanceof Node\Name) {
                $found[$name] = $type->toString();
            } elseif ($type instanceof Node\Identifier) {
                $found[$name] = strtolower($type->toString());
            } else {
                $raw = $this->directTypeInComment($comment, '@param', $name);
                if ($raw !== null) {
                    $low = strtolower($raw);
                    $found[$name] = in_array($low, $builtin, true) ? $low : $this->fullName($raw, $names, $space);
                }
            }
        }

        return $found;
    }

    /** A direct @var or @param type, not the item type of a list. */
    public function directTypeInComment(string $comment, string $tag, string $name = ''): ?string
    {
        $pattern = '~'.$tag.'\s+\\??(\\\\?[A-Za-z_][\w\\\\]*)';
        if ($name !== '') {
            $pattern .= '[^\n$]*\$'.$name.'\b';
        }
        $pattern .= '~';
        return preg_match($pattern, $comment, $m) ? $m[1] : null;
    }

    public function above(array $records, array $byName, string $name): array
    {
        $found = [];
        for ($queue = [$name]; $queue;) {
            $one = $records[$byName[array_pop($queue)] ?? -1] ?? null;
            foreach ($one ? [...($one['ext'] ?? []), ...($one['impl'] ?? [])] : [] as $parent) {
                if (!isset($found[$parent])) {
                    $found[$parent] = true;
                    $queue[] = $parent;
                }
            }
        }

        return array_keys($found);
    }

    public function childrenOf(array $records): array
    {
        $children = [];
        foreach ($records as $one) {
            foreach ([...($one['ext'] ?? []), ...($one['impl'] ?? [])] as $parent) {
                $children[$parent][] = $one['name'];
            }
        }

        return $children;
    }

    /** Give the class with the loop its group: the classes that implement the type of the parts, at least three. */
    public function join(array &$records): void
    {
        foreach ($this->signs as $sign) {
            $sign->join($this, $records);
        }
        foreach ($this->signs as $sign) {
            if (method_exists($sign, 'settle')) {
                $sign->settle($this, $records);
            }
        }
    }

    /** The way one wrapper takes: a pass wins, else the first way in sorted order. */
    public function wrapperWay(array $calls): string
    {
        $ways = array_unique(array_column($calls, 1));
        sort($ways);

        return in_array('pass', $ways, true) ? 'pass' : $ways[0];
    }

    /** Whether all forwards of a class go through one kept property. */
    public function oneWrapperSide(array $calls): bool
    {
        return count(array_unique(array_column($calls, 3))) === 1;
    }

    /**
     * One group for all classes that wrap one type; a class alone is a group too.
     * Rows are [name, type or null, file, line, methods passed on (optional)]; a null type is named by $resolveType.
     */
    public function joinOneClass(array &$records, array $single, string $kind, ?callable $resolveType = null): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        $groups = [];
        foreach ($single as $row) {
            [$name, $type, $file, $line] = $row;
            if (!isset($byName[$name])) {
                continue;
            }
            $above = $this->above($records, $byName, $name);
            if ($type !== null && !in_array($type, $above, true)) {
                continue; // it only uses an object with a method of the same name
            }
            $same = $row[4] ?? [];
            if ($same) {
                // a wrapper passes on at least half of what the type can do; one shared name is a question to a parent in a tree
                $can = array_filter(array_keys($records[$byName[$type ?? ''] ?? -1]['methods'] ?? []), fn (string $one) => !str_starts_with($one, '__'));
                if (2 * count(array_intersect($same, $can)) < count($can)) {
                    continue;
                }
            }
            if ($type === null && $resolveType !== null) {
                $type = $resolveType($records, $byName, $name, $same);
                if ($type === null) {
                    continue;
                }
            }
            $groups[$type ?? $name][] = [$type ?? $name, $name, $file, $line];
        }
        foreach ($groups as $all) {
            [$type, $name, $file, $line] = $all[0];
            $parts = array_column($all, 1);
            sort($parts);
            $records[$byName[$name]]['groups'][] = ['kind' => $kind, 'name' => strtr($type, '\\', '.'),
                'file' => $file, 'line' => $line, 'parts' => $parts];
        }
    }

    /** One group per class: rows are [name, file, line]. */
    public function joinSingleClass(array &$records, array $single, string $kind): void
    {
        $byName = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
        }
        foreach ($single as [$name, $file, $line]) {
            if (!isset($byName[$name])) {
                continue;
            }
            $records[$byName[$name]]['groups'][] = ['kind' => $kind, 'name' => strtr($name, '\\', '.'),
                'file' => $file, 'line' => $line, 'parts' => [$name]];
        }
    }

    /** Give the class with the loop its group: the classes that implement the type of the parts, at least three. */
    public function joinLoops(array &$records, array $loops, string $kind): void
    {
        $byName = $children = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
            foreach ([...($one['ext'] ?? []), ...($one['impl'] ?? [])] as $parent) {
                $children[$parent][] = $one['name'];
            }
        }
        foreach ($loops as [$type, $file, $line, $owner]) {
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
                $records[$byName[$owner]]['groups'][] = ['kind' => $kind, 'name' => strtr($type, '\\', '.'),
                    'file' => $file, 'line' => $line, 'parts' => $parts];
            }
        }
    }

    /** Calls a class passes to an object it holds: type => [[call, way, own method, property], ...]. */
    public function wrapperForwards(Node\Stmt\Class_ $class): array
    {
        $given = $this->givenObjects($class);
        [$late, $getters] = $this->lateObjects($class);
        $forwards = [];
        foreach ($class->getMethods() as $method) {
            $steps = $method->stmts ?? [];
            $own = $method->name->toString();
            foreach ($this->finder->findInstanceOf($steps, Node\Expr\MethodCall::class) as $call) {
                if (!$call->name instanceof Node\Identifier) {
                    continue;
                }
                $property = $this->propertyIn($call->var) ?? $getters[$this->ownCall($call->var)] ?? null;
                if ($call->name->toString() === $own && isset($late[$property])) {
                    $forwards[$late[$property]][] = [$call, 'decide', $own, $property];
                } elseif ($call->name->toString() === $own && isset($given[$property])) {
                    $forwards[$given[$property]][] = [$call, $this->wayOf($steps, $call), $own, $property];
                }
            }
        }

        return $forwards;
    }

    /**
     * What a method does with the call to the object it holds. Always passes it on: pass. Refuses, or gives what it has
     * kept: decide. Does the work itself on some way and passes it on otherwise: choose.
     */
    private function wayOf(array $steps, Node $call): string
    {
        $holds = fn ($in) => (bool) $this->finder->findFirst($in, fn (Node $n) => $n === $call);
        $passes = fn ($in) => (bool) $this->finder->findFirst($in, fn (Node $n) => $n instanceof Node\Expr\MethodCall && $n->name instanceof Node\Identifier
            && $n->name->toString() === $call->name->toString());
        foreach ($this->finder->find($steps, fn (Node $n) => $n instanceof Node\Expr\BinaryOp\Coalesce || $n instanceof Node\Expr\AssignOp\Coalesce) as $either) {
            [$kept, $made] = $either instanceof Node\Expr\BinaryOp\Coalesce ? [$either->left, $either->right] : [$either->var, $either->expr];
            if ($this->isKept($kept) && $holds([$made])) {
                return 'decide';
            }
        }
        foreach ($steps as $i => $step) {
            if ($step instanceof Node\Stmt\If_ && $holds($step->stmts)) {
                $keeps = $this->finder->findFirst($step->stmts, fn (Node $n) => $n instanceof Node\Expr\Assign && $this->isKept($n->var) && $holds([$n->expr]));
                $rest = $step->else ? $step->else->stmts : array_slice($steps, $i + 1);

                // `if (!$this->work($x)) { $next->send($x); }` tries itself first; any other lone condition only lets the call through
                $tried = $step->cond instanceof Node\Expr\BooleanNot && $step->cond->expr instanceof Node\Expr\MethodCall
                    && $step->cond->expr->var instanceof Node\Expr\Variable && $step->cond->expr->var->name === 'this';
                $alone = count($steps) === 1 && !$step->else && !$tried;

                return $keeps || $alone ? 'decide' : ($passes($rest) ? 'pass' : 'choose');
            }
            if ($holds([$step])) {
                return 'pass';
            }
            $last = $step instanceof Node\Stmt\If_ && !$passes([$step]) ? end($step->stmts) : null;
            if ($last instanceof Node\Stmt\Throw_ || $last instanceof Node\Stmt\Expression && $last->expr instanceof Node\Expr\Throw_) {
                return 'decide';
            }
            if ($last instanceof Node\Stmt\Return_) {
                return !$last->expr || $last->expr instanceof Node\Expr\ConstFetch || $this->isKept($last->expr) ? 'decide' : 'choose';
            }
        }

        return 'pass';
    }

    /** $this->kept or $this->kept[$key] */
    public function isKept(Node $expr): bool
    {
        while ($expr instanceof Node\Expr\ArrayDimFetch) {
            $expr = $expr->var;
        }

        return $this->propertyIn($expr) !== null;
    }

    /** Objects a class creates itself when first needed: [property => type, method that gives it => property] */
    private function lateObjects(Node\Stmt\Class_ $class): array
    {
        $types = $late = $getters = [];
        foreach ($class->getProperties() as $property) {
            $type = $property->type instanceof Node\NullableType ? $property->type->type : $property->type;
            if ($type instanceof Node\Name) {
                $types[$property->props[0]->name->toString()] = $type->toString();
            }
        }
        foreach ($class->getMethods() as $method) {
            if ($method->name->toString() === '__construct') {
                continue;
            }
            foreach ($this->finder->find($method->stmts ?? [], fn (Node $n) => $n instanceof Node\Expr\Assign || $n instanceof Node\Expr\AssignOp\Coalesce) as $assign) {
                $property = $this->propertyIn($assign->var);
                if (isset($types[$property]) && ($assign->expr instanceof Node\Expr\New_ || $assign->expr instanceof Node\Expr\FuncCall)) {
                    $late[$property] = $types[$property];
                }
            }
        }
        foreach ($class->getMethods() as $method) {
            foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class) as $return) {
                $given = $return->expr instanceof Node\Expr\Assign || $return->expr instanceof Node\Expr\AssignOp\Coalesce ? $return->expr->var : $return->expr;
                $property = $given ? $this->propertyIn($given) : null;
                if (isset($late[$property])) {
                    $getters[$method->name->toString()] = $property;
                }
            }
        }

        return [$late, $getters];
    }

    /** The name of the method in $this->inner() */
    private function ownCall(Node $expr): ?string
    {
        return $expr instanceof Node\Expr\MethodCall && $this->variable($expr->var) === 'this' && $expr->name instanceof Node\Identifier ? $expr->name->toString() : null;
    }

    /** Objects the constructor takes and keeps: property => type */
    private function givenObjects(Node\Stmt\Class_ $class): array
    {
        $create = $class->getMethod('__construct');
        $kept = $types = [];
        foreach ($create->params ?? [] as $given) {
            $type = $given->type instanceof Node\NullableType ? $given->type->type : $given->type;
            if ($type instanceof Node\Name) {
                $types[$given->var->name] = $type->toString();
                if ($given->flags) {
                    $kept[$given->var->name] = $type->toString();
                }
            }
        }
        foreach ($this->finder->findInstanceOf($create->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            $property = $this->propertyIn($assign->var);
            $type = $types[$this->variable($assign->expr) ?? ''] ?? null;
            if ($property !== null && $type !== null) {
                $kept[$property] = $type;
            }
        }

        return $kept;
    }

    /** Which methods a class calls on itself, and which only create an object. */
    /** Every return gives a new object, at once or through a variable that never held anything else. */
    public function onlyCreates(Node\Stmt\ClassMethod $method): bool
    {
        $isNew = fn (?Node $n) => $n instanceof Node\Expr\New_ && $n->class instanceof Node\Name;
        $made = [];
        foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            $name = $this->variable($assign->var);
            if ($name !== null) {
                $made[$name] = ($made[$name] ?? true) && $isNew($assign->expr);
            }
        }
        $returns = $this->finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class);
        foreach ($returns as $return) {
            if (!$isNew($return->expr) && !($made[$this->variable($return->expr) ?? ''] ?? false)) {
                return false;
            }
        }

        return (bool) $returns;
    }

    /** What a loop over parts does: pick one that fits, or carry the work through each part. */
    public function loopKind(Node\Stmt\Foreach_ $loop, string $part): ?string
    {
        foreach ($loop->stmts as $i => $step) {
            if ($step instanceof Node\Stmt\If_) {
                $refused = $step->cond instanceof Node\Expr\BooleanNot;
                $asked = $this->callOf($refused ? $step->cond->expr : $step->cond, $part);
                $first = $step->stmts[0] ?? null;
                $chosen = $refused ? ($first instanceof Node\Stmt\Continue_ ? array_slice($loop->stmts, $i + 1) : []) : $step->stmts;
                if ($asked && $this->returnsWorkOf($chosen, $part)) {
                    return 'pick';
                }
            }
            $assign = $step instanceof Node\Stmt\Expression && $step->expr instanceof Node\Expr\Assign ? $step->expr : null;
            $result = $assign ? $this->variable($assign->var) : null;
            $call = $result !== null ? $this->callOf($assign->expr, $part) : null;
            foreach ($call->args ?? [] as $given) {
                if ($given instanceof Node\Arg && $this->variable($given->value) === $result) {
                    return 'flow';
                }
            }
        }

        return null;
    }

    private function callOf(Node $expr, string $part): ?Node\Expr\MethodCall
    {
        return $expr instanceof Node\Expr\MethodCall && $this->variable($expr->var) === $part ? $expr : null;
    }

    private function returnsWorkOf(array $steps, string $part): bool
    {
        foreach ($steps as $step) {
            if ($step instanceof Node\Stmt\Return_ && $step->expr) {
                return (bool) $this->finder->findFirst([$step->expr], fn (Node $n) => $n instanceof Node\Expr && $this->callOf($n, $part));
            }
        }

        return false;
    }

    public function variable(?Node $node): ?string
    {
        return $node instanceof Node\Expr\Variable && is_string($node->name) ? $node->name : null;
    }

    /** The property in $this->parts, [...$this->parts] or iterator_to_array($this->parts) */
    public function propertyIn(Node $expr): ?string
    {
        if ($expr instanceof Node\Expr\Array_ && count($expr->items) === 1 && $expr->items[0]->unpack) {
            $expr = $expr->items[0]->value;
        } elseif ($expr instanceof Node\Expr\FuncCall && $expr->name instanceof Node\Name && $expr->name->getLast() === 'iterator_to_array' && isset($expr->args[0]->value)) {
            $expr = $expr->args[0]->value;
        }
        $own = $expr instanceof Node\Expr\PropertyFetch && $this->variable($expr->var) === 'this' && $expr->name instanceof Node\Identifier;

        return $own ? $expr->name->toString() : null;
    }

    /** Variables of a method that hold the parts, for example sorted first: name => property */
    public function copiesOfProperties(Node\Stmt\ClassMethod $method): array
    {
        $copies = [];
        foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            $name = $this->variable($assign->var);
            if ($name !== null) {
                // a variable that later takes something else holds no parts for sure
                $copies[$name] = array_key_exists($name, $copies) ? null : $this->propertyIn($assign->expr);
            }
        }

        return $copies;
    }

    /** Types the comments name for lists of parts: property => full name of the class */
    public function partTypes(Node\Stmt\Class_ $class, array $names): array
    {
        $found = [];
        foreach ($class->getProperties() as $property) {
            $found[$property->props[0]->name->toString()] = $this->typeInComment($property->getDocComment()?->getText() ?? '', '@var');
        }
        $create = $class->getMethod('__construct');
        foreach ($create->params ?? [] as $given) {
            if ($given->flags) { // private iterable $parts in the constructor is a property too
                $name = $given->var->name;
                $found[$name] = $this->typeInComment($given->getDocComment()?->getText() ?? '', '@var')
                    ?? $this->typeInComment($create->getDocComment()?->getText() ?? '', '@param', $name);
            }
        }
        $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';

        return array_map(fn (string $type) => $this->fullName($type, $names, $space), array_filter($found));
    }

    public function typeInComment(string $comment, string $tag, string $name = ''): ?string
    {
        $tail = $name === '' ? '' : '[^\n$]*\$'.$name.'\b';
        $type = '(?:[^\n$]*?\b(?:iterable|array|list|Traversable|Collection)<(?:[^,<>\n]+,\s*)?|(?:iterable\|)?)\s*(\\\\?[A-Za-z_][\w\\\\]*)(?:>|\[\])';

        return preg_match('~'.$tag.'\s+'.$type.$tail.'~', $comment, $m) ? $m[1] : null;
    }

    public function fullName(string $type, array $names, string $space): string
    {
        if ($type[0] === '\\') {
            return substr($type, 1);
        }
        [$first, $rest] = explode('\\', $type, 2) + [1 => null];
        $start = $names[$first] ?? ($space === '' ? $first : $space.'\\'.$first);

        return $rest === null ? $start : $start.'\\'.$rest;
    }

    /** Names the file brings in with "use": short => full */
    public function importedNames(array $ast): array
    {
        $names = [];
        foreach ($this->finder->findInstanceOf($ast, Node\Stmt\Use_::class) as $use) {
            foreach ($use->uses as $one) {
                $names[$one->getAlias()->toString()] = $one->name->toString();
            }
        }
        foreach ($this->finder->findInstanceOf($ast, Node\Stmt\GroupUse::class) as $use) {
            foreach ($use->uses as $one) {
                $names[$one->getAlias()->toString()] = $use->prefix->toString().'\\'.$one->name->toString();
            }
        }

        return $names;
    }
}
