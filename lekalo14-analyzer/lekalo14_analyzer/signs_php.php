<?php
// How design patterns look in the words of PHP, the twin of signs_py.py: read() takes one file, join() sees all classes.
// A manager gets its parts as a property, "@var iterable<PartInterface>", and goes over them in a loop.
//   Strategy: every part is asked whether it fits, the one that fits does the work:  if ($part->supports($x)) return $part->do($x);
//   Pipes and Filters: every part changes the result of the part before it:          $x = $part->change($x);
//   Factory Method: a parent calls its own method, and its children return a new object from it: return new Product(…);
// One class is enough for these:
//   Decorator: a class gets an object of its own interface and calls the same method on it: $this->inner->send($x) inside send().
//   Proxy: the same, but the class decides about the object: it creates it when first needed, or the call may not reach it.
//   Chain of Responsibility: the class does the work itself or passes it to the next one; the next one is an object it holds,
//   or comes with the call: handle($request, $next).
//   Composite: a class goes over a list of objects of its own interface and calls the same method on each.
//   Iterator: a class implements Iterator or IteratorAggregate.   Singleton: a closed constructor and one kept object.
//   Visitor: a class hands itself over: $visitor->visitText($this).
use PhpParser\Node;
use PhpParser\NodeFinder;

class PhpSigns
{
    /** One entry per loop: [kind, type of the parts, file, line, class with the loop] */
    private array $loops = [];
    /** Class => method => [line where the class calls it on itself, whether it only returns new objects] */
    private array $methods = [];
    /** One entry per class: [kind, class, type it must be, file, line] */
    private array $single = [];
    /** Class => field => [base type, item type, is a collection] */
    private array $fields = [];
    /** [context, family, field, file, line] */
    private array $stateCalls = [];
    /** [writer, target or null, field, assigned class, file, line, writing method] */
    private array $stateWrites = [];
    /** Class => method => field */
    private array $setters = [];
    /** [writer, target or null, method, assigned class, file, line, calling method] */
    private array $setterCalls = [];
    /** Class => method => calling methods on $this */
    private array $callers = [];
    /** [class, method, file, line] */
    private array $copies = [];
    /** [method, receiver type, file, line] */
    private array $keptCalls = [];
    /** [receiver type, file, line] */
    private array $keptClones = [];
    private NodeFinder $finder;
    /** @var object[] The signs of the folder signs/php, in the order of their file names */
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
        $paths = glob(__DIR__.'/signs/php/*.php') ?: [];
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
        foreach ($classes as $class) {
            $this->readMethods($class);
            $types = $this->partTypes($class, $names);
            $this->readOneClass($class, $types, $file);
            $this->readStatePrototype($class, $names, $file);
            if (!$types) {
                continue;
            }
            foreach ($class->getMethods() as $method) {
                $copies = $this->copiesOfProperties($method);
                foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Foreach_::class) as $loop) {
                    $property = $this->propertyIn($loop->expr) ?? $copies[$this->variable($loop->expr)] ?? null;
                    $part = $this->variable($loop->valueVar);
                    $kind = $part !== null && isset($types[$property]) ? $this->kindOf($loop, $part) : null;
                    if ($kind) {
                        $this->loops[] = [$kind, $types[$property], $file, $loop->getStartLine(), $class->namespacedName->toString()];
                    }
                }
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

    /** The class of an expression a method is called on: self, a field or a parameter. */
    public function receiverType(Node $expr, string $class, ?Node\Stmt\ClassMethod $method, array $names, array $fields, array $local, string $space): ?string
    {
        return $this->valueType($expr, $class, $method, $names, $fields, $local, $space)[0];
    }

    /** The class of a kept object an expression names, or null when it is not kept in a field or array. */
    public function keptReceiverType(Node $expr, string $class, ?Node\Stmt\ClassMethod $method, array $names, array $fields, array $local, string $space): ?string
    {
        if ($expr instanceof Node\Expr\PropertyFetch) {
            $prop = $this->propertyIn($expr);
            if ($prop !== null && isset($fields[$prop])) {
                $info = $fields[$prop];
                if ($info[0] && !$info[2]) {
                    return $info[0];
                }
                return null;
            }
            if ($expr->name instanceof Node\Identifier) {
                $base = $this->valueType($expr->var, $class, $method, $names, $fields, $local, $space);
                if ($base[0] && isset($this->fields[$base[0]][$expr->name->toString()])) {
                    $info = $this->fields[$base[0]][$expr->name->toString()];
                    if ($info[0] && !$info[2]) {
                        return $info[0];
                    }
                }
            }
            return null;
        }
        if ($expr instanceof Node\Expr\ArrayDimFetch) {
            $info = $this->valueType($expr->var, $class, $method, $names, $fields, $local, $space);
            if ($info[1]) {
                return $info[1];
            }
            return $info[0] ?: null;
        }
        if ($expr instanceof Node\Expr\MethodCall && $expr->name instanceof Node\Identifier
            && in_array(strtolower($expr->name->toString()), ['get', 'first', 'last', 'pop', 'shift', 'find'], true)) {
            $info = $this->valueType($expr->var, $class, $method, $names, $fields, $local, $space);
            if ($info[1]) {
                return $info[1];
            }
            return $info[0] ?: null;
        }

        return null;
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

    /** State: calls on a state field, and the places that put another state into it. */
    private function readStatePrototype(Node\Stmt\Class_ $class, array $names, string $file): void
    {
        if (preg_match('~(^|/)(tests?|Tests?)(/|$)~', $file)) {
            return;
        }
        $name = $class->namespacedName->toString();
        $space = $class->namespacedName->slice(0, -1)?->toString() ?? '';
        $fields = $this->fields[$name] ?? [];
        foreach ($class->getMethods() as $method) {
            $methodName = $method->name->toString();
            foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                if ($call->name instanceof Node\Identifier && $this->variable($call->var) === 'this') {
                    $this->callers[$name][$call->name->toString()][$methodName] = true;
                }
            }
        }
        foreach ($class->getMethods() as $method) {
            $methodName = $method->name->toString();
            $local = $this->methodParamTypes($method, $names, $space);
            $params = [];
            foreach ($method->params as $param) {
                $paramName = $this->variable($param->var);
                if ($paramName !== null) {
                    $params[$paramName] = true;
                }
            }
            if ($methodName !== '__construct') {
                foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
                    $prop = $this->propertyIn($assign->var);
                    $value = $this->variable($assign->expr);
                    if ($prop !== null && $value !== null && isset($params[$value])) {
                        $this->setters[$name][$methodName] = $prop;
                    }
                }
            }
            $isCreate = $methodName === '__construct';
            foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                if (!$call->name instanceof Node\Identifier) {
                    continue;
                }
                $called = $call->name->toString();
                $prop = $this->propertyIn($call->var);
                if (!$isCreate && $prop !== null && isset($fields[$prop]) && $fields[$prop][0] && !$fields[$prop][2]) {
                    $this->stateCalls[] = [$name, $fields[$prop][0], $prop, $file, $call->getStartLine()];
                }
                $kept = $this->keptReceiverType($call->var, $name, $method, $names, $fields, $local, $space);
                if ($kept !== null) {
                    $this->keptCalls[] = [$called, $kept, $file, $call->getStartLine()];
                }
                if (!$isCreate) {
                    $target = $this->receiverType($call->var, $name, $method, $names, $fields, $local, $space);
                    foreach ($call->args as $arg) {
                        if (!isset($arg->value)) {
                            continue;
                        }
                        $argType = $this->valueType($arg->value, $name, $method, $names, $fields, $local, $space)[0];
                        if ($argType !== null) {
                            $this->setterCalls[] = [$name, $target, $called, $argType, $file, $call->getStartLine(), $methodName];
                        }
                    }
                }
            }
            if ($methodName !== '__construct') {
                foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
                    $prop = $this->propertyIn($assign->var);
                    if ($prop !== null) {
                        $type = $this->valueType($assign->expr, $name, $method, $names, $fields, $local, $space)[0];
                        if ($type !== null) {
                            $this->stateWrites[] = [$name, $name, $prop, $type, $file, $assign->getStartLine(), $methodName];
                        }
                    } elseif ($assign->var instanceof Node\Expr\PropertyFetch && $assign->var->name instanceof Node\Identifier) {
                        $target = $this->receiverType($assign->var->var, $name, $method, $names, $fields, $local, $space);
                        $type = $this->valueType($assign->expr, $name, $method, $names, $fields, $local, $space)[0];
                        if ($type !== null) {
                            $this->stateWrites[] = [$name, $target, $assign->var->name->toString(), $type, $file, $assign->getStartLine(), $methodName];
                        }
                    }
                }
            }
            foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\Clone_::class) as $clone) {
                $type = $this->keptReceiverType($clone->expr, $name, $method, $names, $fields, $local, $space);
                if ($type !== null) {
                    $this->keptClones[] = [$type, $file, $clone->getStartLine()];
                }
            }
            $this->readCopyMethod($method, $name, $file);
        }
    }

    /** A method that gives a copy of itself, not a new value built by changing the copy. */
    private function readCopyMethod(Node\Stmt\ClassMethod $method, string $class, string $file): void
    {
        $methodName = $method->name->toString();
        if ($methodName === '__construct' || in_array(strtolower($methodName), ['snapshot', 'save', 'memento'], true)) {
            return; // a copy handed out for later restoring is a memento, not a prototype
        }
        if ($methodName !== '__clone') {
            foreach ($method->params as $param) {
                if (!$param->variadic && $param->default === null) {
                    return;
                }
            }
        }
        if ($methodName === '__clone') {
            foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\Clone_::class) as $clone) {
                if ($this->isKept($clone->expr)) {
                    $this->copies[] = [$class, $methodName, $file, $method->getStartLine()];
                    return;
                }
            }
            return;
        }
        $copied = $mutated = [];
        foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\Assign::class) as $assign) {
            $name = $this->variable($assign->var);
            if ($name !== null) {
                if ($assign->expr instanceof Node\Expr\Clone_ && $this->variable($assign->expr->expr) === 'this') {
                    $copied[$name] = true;
                } else {
                    unset($copied[$name]);
                }
            } else {
                $root = $this->rootVariable($assign->var);
                if ($root !== null && isset($copied[$root])) {
                    $mutated[$root] = true;
                }
            }
        }
        foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
            $root = $this->rootVariable($call->var);
            if ($root !== null && isset($copied[$root])) {
                $mutated[$root] = true;
            }
        }
        foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Stmt\Return_::class) as $return) {
            if ($return->expr instanceof Node\Expr\Clone_ && $this->variable($return->expr->expr) === 'this') {
                $this->copies[] = [$class, $methodName, $file, $method->getStartLine()];
                return;
            }
            $name = $this->variable($return->expr);
            if ($name !== null && isset($copied[$name]) && !isset($mutated[$name])) {
                $this->copies[] = [$class, $methodName, $file, $method->getStartLine()];
                return;
            }
        }
    }

    public function rootVariable(Node $node): ?string
    {
        while ($node instanceof Node\Expr\PropertyFetch || $node instanceof Node\Expr\ArrayDimFetch || $node instanceof Node\Expr\MethodCall) {
            $node = $node->var;
        }
        return $this->variable($node);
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

    /** A context calls its state field, and another class of that family changes the field. */
    private function joinStates(array &$records, array $byName): void
    {
        $children = $this->childrenOf($records);
        $below = function (string $family, string $owner) use ($records, $byName, $children): array {
            $parts = [];
            for ($queue = [$family], $seen = [$family => true]; $queue;) {
                $name = array_pop($queue);
                foreach ($children[$name] ?? [] as $child) {
                    if (!isset($seen[$child])) {
                        $seen[$child] = true;
                        $queue[] = $child;
                        if (isset($byName[$child]) && ($records[$byName[$child]]['kind'] ?? null) === 'class' && $child !== $owner) {
                            $parts[] = $child;
                        }
                    }
                }
            }
            sort($parts);
            return $parts;
        };
        $groups = [];
        foreach ($this->stateCalls as [$context, $family, $field, $file, $line]) {
            if (!isset($byName[$context], $byName[$family])) {
                continue;
            }
            foreach (array_merge([$family], $this->above($records, $byName, $family)) as $candidate) {
                if (!isset($byName[$candidate])) {
                    continue;
                }
                $parts = $below($candidate, $context);
                if (count($parts) < 3) {
                    continue;
                }
                $familySet = array_fill_keys($parts, true);
                $own = $this->setters[$context] ?? [];
                $live = function (string $method) use ($context): bool {
                    // a writing method counts unless it is the constructor or only constructors call it
                    if ($method === '__construct') {
                        return false;
                    }
                    $srcs = array_keys($this->callers[$context][$method] ?? []);
                    return !$srcs || array_diff($srcs, ['__construct']);
                };
                $chosen = null;
                foreach ($this->stateWrites as [$writer, $target, $name, $assigned, $wfile, $wline, $_caller]) {
                    if ($name === $field && isset($familySet[$assigned]) && $assigned !== $family && $assigned !== $candidate
                        && isset($familySet[$writer]) && $assigned !== $writer && in_array($target, [$context, null], true)) {
                        $chosen = [$wfile, $wline];
                        break;
                    }
                }
                if ($chosen === null) {
                    foreach ($this->setterCalls as [$writer, $target, $method, $assigned, $wfile, $wline, $_caller]) {
                        if (isset($familySet[$assigned]) && $assigned !== $family && $assigned !== $candidate
                            && ($own[$method] ?? null) === $field
                            && isset($familySet[$writer]) && $assigned !== $writer && in_array($target, [$context, null], true)) {
                            $chosen = [$wfile, $wline];
                            break;
                        }
                    }
                }
                if ($chosen === null) {
                    $byMethod = [];
                    foreach ($this->stateWrites as [$writer, $target, $name, $assigned, $_f, $_l, $caller]) {
                        if ($writer === $context && $target === $context && $name === $field && isset($familySet[$assigned])
                            && $assigned !== $family && $assigned !== $candidate && $live($caller)) {
                            $byMethod[$caller][$assigned] = true;
                        }
                    }
                    foreach ($this->setterCalls as [$writer, $target, $method, $assigned, $_f, $_l, $caller]) {
                        if ($writer === $context && $target === $context && ($own[$method] ?? null) === $field
                            && isset($familySet[$assigned]) && $assigned !== $family && $assigned !== $candidate && $live($caller)) {
                            $byMethod[$caller][$assigned] = true;
                        }
                    }
                    $all = [];
                    foreach ($byMethod as $assigned) {
                        $all += $assigned;
                    }
                    if (count($byMethod) >= 2 && count($all) >= 2) {
                        foreach ($this->stateWrites as [$writer, $target, $name, $assigned, $wfile, $wline, $caller]) {
                            if ($writer === $context && $target === $context && $name === $field && isset($byMethod[$caller])) {
                                $chosen = [$wfile, $wline];
                                break;
                            }
                        }
                        if ($chosen === null) {
                            foreach ($this->setterCalls as [$writer, $target, $method, $assigned, $wfile, $wline, $caller]) {
                                if ($writer === $context && $target === $context && isset($byMethod[$caller])) {
                                    $chosen = [$wfile, $wline];
                                    break;
                                }
                            }
                        }
                    }
                }
                if ($chosen !== null) {
                    $groups[$context.'|'.$candidate] ??= [$context, $candidate, $field, $chosen[0], $chosen[1], $parts];
                    break;
                }
            }
        }
        foreach ($groups as [$context, $family, $field, $file, $line, $parts]) {
            $records[$byName[$context]]['groups'][] = ['kind' => 'state', 'name' => strtr($family, '\\', '.'), 'file' => $file,
                'line' => $line, 'parts' => $parts];
        }
    }

    /** A class gives copies of itself and a kept object of its type asks for one. */
    private function joinPrototypes(array &$records, array $byName): void
    {
        $seen = [];
        foreach ($this->copies as [$class, $method, $file, $line]) {
            if (!isset($byName[$class]) || isset($seen[$class.'|'.$method])) {
                continue;
            }
            $kind = $records[$byName[$class]]['kind'] ?? null;
            if (in_array($kind, ['interface', 'module'], true)) {
                continue;
            }
            $ok = false;
            if ($method === '__clone') {
                foreach ($this->keptClones as [$receiver, $cfile, $cline]) {
                    if ($receiver === $class || in_array($class, $this->above($records, $byName, $receiver), true)) {
                        $ok = true;
                        break;
                    }
                }
            } else {
                foreach ($this->keptCalls as [$called, $receiver, $cfile, $cline]) {
                    if ($called === $method && ($receiver === $class || in_array($class, $this->above($records, $byName, $receiver), true))) {
                        $ok = true;
                        break;
                    }
                }
            }
            if ($ok) {
                $seen[$class.'|'.$method] = true;
                $records[$byName[$class]]['groups'][] = ['kind' => 'prototype',
                    'name' => strtr($class, '\\', '.').'::'.$method, 'file' => $file, 'line' => $line, 'parts' => [$class]];
            }
        }
    }

    /** Give the class with the loop its group: the classes that implement the type of the parts, at least three. */
    public function join(array &$records): void
    {
        $byName = $children = [];
        foreach ($records as $i => $one) {
            $byName[$one['name']] = $i;
            foreach ([...($one['ext'] ?? []), ...($one['impl'] ?? [])] as $parent) {
                $children[$parent][] = $one['name'];
            }
        }
        $this->joinSingle($records, $byName);
        $this->joinFactoryMethods($records, $byName);
        $this->joinStates($records, $byName);
        $this->joinPrototypes($records, $byName);
        foreach ($this->loops as [$kind, $type, $file, $line, $owner]) {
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
                $records[$byName[$owner]]['groups'][] = ['kind' => $kind, 'name' => strtr($type, '\\', '.'), 'file' => $file, 'line' => $line, 'parts' => $parts];
            }
        }
        foreach ($this->signs as $sign) {
            $sign->join($this, $records);
        }
        $this->oneNamePerClass($records);
    }

    /** An active record is no domain model and no repository: its parts leave those groups. */
    private function oneNamePerClass(array &$records): void
    {
        $rows = [];
        foreach ($records as $one) {
            foreach ($one['groups'] ?? [] as $group) {
                if ($group['kind'] === 'active_record') {
                    $rows = [...$rows, ...$group['parts']];
                }
            }
        }
        if (!$rows) {
            return;
        }
        foreach ($records as &$one) {
            foreach ($one['groups'] ?? [] as $i => $group) {
                if ($group['kind'] === 'domain_model' || $group['kind'] === 'repository') {
                    $one['groups'][$i]['parts'] = array_values(array_diff($group['parts'], $rows));
                    if (count($one['groups'][$i]['parts']) < 3) {
                        unset($one['groups'][$i]);
                    }
                }
            }
            $one['groups'] = array_values($one['groups'] ?? []);
        }
        unset($one);
    }

    /** Signs one class shows alone; join() then asks whether the class is of the type it wraps. */
    private function readOneClass(Node\Stmt\Class_ $class, array $lists, string $file): void
    {
        $name = $class->namespacedName->toString();
        $given = $this->givenObjects($class);
        [$late, $getters] = $this->lateObjects($class);
        $forwards = [];
        $add = function (string $kind, Node $place, ?string $type = null, array $same = []) use ($name, $file): void {
            $this->single[$kind.$name] ??= [$kind, $name, $type, $file, $place->getStartLine(), $same];
        };
        foreach ($class->implements as $one) {
            if (in_array($one->toString(), ['Iterator', 'IteratorAggregate'], true)) {
                $add('iterator', $class);
            }
        }
        foreach ($class->getMethods() as $method) {
            $steps = $method->stmts ?? [];
            $own = $method->name->toString();
            foreach ($this->finder->findInstanceOf($steps, Node\Expr\MethodCall::class) as $call) {
                if (!$call->name instanceof Node\Identifier) {
                    continue;
                }
                $property = $this->propertyIn($call->var) ?? $getters[$this->ownCall($call->var)] ?? null;
                if ($call->name->toString() === $own && isset($late[$property])) {
                    $forwards[$late[$property]][] = [$call, 'proxy', $own, $property];
                } elseif ($call->name->toString() === $own && isset($given[$property])) {
                    $forwards[$given[$property]][] = [$call, $this->wayOf($steps, $call), $own, $property];
                }
                foreach ($method->params as $param) {
                    // handle($request, $next): $next->handle($request), or $stack->next()->handle($request, $stack)
                    $next = $call->var instanceof Node\Expr\MethodCall && $call->var->name instanceof Node\Identifier && $call->var->name->toString() === 'next'
                        ? $call->var->var : $call->var;
                    $type = $param->type instanceof Node\NullableType ? $param->type->type : $param->type;
                    if ($call->name->toString() === $own && $type instanceof Node\Name && count($method->params) > 1 && $this->variable($next) === $this->variable($param->var)) {
                        if ($next !== $call->var || strtolower($param->var->name) === 'next') {
                            $add('chain_of_responsibility', $call, null, [$own]);
                        }
                    }
                }
                $visitor = $this->variable($call->var);
                $handed = $call->args[0] ?? null;
                if ($visitor !== null && $handed instanceof Node\Arg && $this->variable($handed->value) === 'this' && preg_match('~^(visit|walk)[A-Z]~', $call->name->toString())
                    && array_filter($method->params, fn ($p) => $this->variable($p->var) === $visitor)) {
                    $add('visitor', $call);
                }
            }
            foreach ($this->finder->findInstanceOf($steps, Node\Expr\FuncCall::class) as $call) {
                if ($this->variable($call->name) === 'next' && array_filter($method->params, fn ($p) => $this->variable($p->var) === 'next')) {
                    $add('chain_of_responsibility', $call, null, [$own]); // handle($request, callable $next)
                }
            }
            foreach ($this->finder->findInstanceOf($steps, Node\Stmt\Foreach_::class) as $loop) {
                $property = $this->propertyIn($loop->expr);
                $part = $this->variable($loop->valueVar);
                if (isset($lists[$property]) && $part !== null && $this->finder->findFirst($loop->stmts, fn (Node $n) => $n instanceof Node\Expr
                    && $this->callOf($n, $part)?->name instanceof Node\Identifier && $n->name->toString() === $own)) {
                    $add('composite', $loop, $lists[$property]);
                }
            }
        }
        foreach ($forwards as $type => $calls) {
            if (count(array_unique(array_column($calls, 3))) > 1) {
                continue; // a node with two sides, not a wrapper
            }
            // a class with one method that always passes the call on only adds something of its own
            $ways = array_unique(array_column($calls, 1));
            sort($ways);
            $add(in_array('decorator', $ways, true) ? 'decorator' : $ways[0], $calls[0][0], $type, array_unique(array_column($calls, 2)));
        }
        $create = $class->getMethod('__construct');
        foreach ($create && !$create->isPublic() ? $class->getMethods() : [] as $method) {
            // the only object is made here and kept in a static property
            $kept = $method->isStatic() ? $this->finder->findFirst($method->stmts ?? [], fn (Node $n) => ($n instanceof Node\Expr\Assign || $n instanceof Node\Expr\AssignOp\Coalesce)
                && $n->var instanceof Node\Expr\StaticPropertyFetch && $n->expr instanceof Node\Expr\New_ && $n->expr->class instanceof Node\Name
                && in_array($n->expr->class->toString(), ['self', 'static', $name], true)) : null;
            if ($kept) {
                $add('singleton', $kept);
            }
        }
    }

    /**
     * What a method does with the call to the object it holds. Always passes it on: decorator. Refuses, or gives what it
     * has kept: proxy. Does the work itself on some way and passes it on otherwise: chain_of_responsibility.
     */
    private function wayOf(array $steps, Node $call): string
    {
        $holds = fn ($in) => (bool) $this->finder->findFirst($in, fn (Node $n) => $n === $call);
        $passes = fn ($in) => (bool) $this->finder->findFirst($in, fn (Node $n) => $n instanceof Node\Expr\MethodCall && $n->name instanceof Node\Identifier
            && $n->name->toString() === $call->name->toString());
        foreach ($this->finder->find($steps, fn (Node $n) => $n instanceof Node\Expr\BinaryOp\Coalesce || $n instanceof Node\Expr\AssignOp\Coalesce) as $either) {
            [$kept, $made] = $either instanceof Node\Expr\BinaryOp\Coalesce ? [$either->left, $either->right] : [$either->var, $either->expr];
            if ($this->isKept($kept) && $holds([$made])) {
                return 'proxy';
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

                return $keeps || $alone ? 'proxy' : ($passes($rest) ? 'decorator' : 'chain_of_responsibility');
            }
            if ($holds([$step])) {
                return 'decorator';
            }
            $last = $step instanceof Node\Stmt\If_ && !$passes([$step]) ? end($step->stmts) : null;
            if ($last instanceof Node\Stmt\Throw_ || $last instanceof Node\Stmt\Expression && $last->expr instanceof Node\Expr\Throw_) {
                return 'proxy';
            }
            if ($last instanceof Node\Stmt\Return_) {
                return !$last->expr || $last->expr instanceof Node\Expr\ConstFetch || $this->isKept($last->expr) ? 'proxy' : 'chain_of_responsibility';
            }
        }

        return 'decorator';
    }

    /** $this->kept or $this->kept[$key] */
    private function isKept(Node $expr): bool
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

    /** One group for all classes that wrap the same type; a class alone is a group too. */
    private function joinSingle(array &$records, array $byName): void
    {
        $groups = [];
        foreach ($this->single as [$kind, $name, $type, $file, $line, $same]) {
            $above = [];
            for ($queue = [$name]; $queue;) {
                $one = $records[$byName[array_pop($queue)] ?? -1] ?? null;
                foreach ($one ? [...$one['ext'], ...$one['impl']] : [] as $parent) {
                    if (!isset($above[$parent])) {
                        $above[$parent] = true;
                        $queue[] = $parent;
                    }
                }
            }
            if ($type !== null && !isset($above[$type])) {
                continue; // it only uses an object with a method of the same name
            }
            // a wrapper passes on at least half of what the type can do; one shared name is a question to a parent in a tree
            $can = array_filter(array_keys($records[$byName[$type ?? ''] ?? -1]['methods'] ?? []), fn (string $one) => !str_starts_with($one, '__'));
            if ($same && 2 * count(array_intersect($same, $can)) < count($can)) {
                continue;
            }
            if ($type === null && $kind === 'chain_of_responsibility') {
                // the links share the method: a parent has it, or a parent from a library may have it
                $type = array_values(array_filter(array_keys($above), fn (string $one) => !isset($byName[$one]) || isset($records[$byName[$one]]['methods'][$same[0]])))[0] ?? null;
                if ($type === null) {
                    continue;
                }
            }
            if ($type === null && $kind === 'visitor') {
                $type = array_key_first($above);
            }
            $groups[$kind.' '.($type ?? $name)][] = [$kind, $type ?? $name, $name, $file, $line];
        }
        foreach ($groups as $all) {
            [$kind, $type, $name, $file, $line] = $all[0];
            $parts = array_column($all, 2);
            sort($parts);
            $records[$byName[$name]]['groups'][] = ['kind' => $kind, 'name' => strtr($type, '\\', '.'), 'file' => $file, 'line' => $line, 'parts' => $parts];
        }
    }

    /** Which methods a class calls on itself, and which only create an object. */
    private function readMethods(Node\Stmt\Class_ $class): void
    {
        $found = [];
        foreach ($class->getMethods() as $method) {
            $found[$method->name->toString()]['creates'] = $this->onlyCreates($method);
            foreach ($this->finder->findInstanceOf($method->stmts ?? [], Node\Expr\MethodCall::class) as $call) {
                if ($this->variable($call->var) === 'this' && $call->name instanceof Node\Identifier) {
                    $found[$call->name->toString()]['called'] ??= $call->getStartLine();
                }
            }
        }
        $this->methods[$class->namespacedName->toString()] = $found;
    }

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

    /** A method the parent has and calls itself, and three or more children create the object in. */
    private function joinFactoryMethods(array &$records, array $byName): void
    {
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

    private function kindOf(Node\Stmt\Foreach_ $loop, string $part): ?string
    {
        foreach ($loop->stmts as $i => $step) {
            if ($step instanceof Node\Stmt\If_) {
                $refused = $step->cond instanceof Node\Expr\BooleanNot;
                $asked = $this->callOf($refused ? $step->cond->expr : $step->cond, $part);
                $first = $step->stmts[0] ?? null;
                $chosen = $refused ? ($first instanceof Node\Stmt\Continue_ ? array_slice($loop->stmts, $i + 1) : []) : $step->stmts;
                if ($asked && $this->returnsWorkOf($chosen, $part)) {
                    return 'strategy';
                }
            }
            $assign = $step instanceof Node\Stmt\Expression && $step->expr instanceof Node\Expr\Assign ? $step->expr : null;
            $result = $assign ? $this->variable($assign->var) : null;
            $call = $result !== null ? $this->callOf($assign->expr, $part) : null;
            foreach ($call->args ?? [] as $given) {
                if ($given instanceof Node\Arg && $this->variable($given->value) === $result) {
                    return 'pipes_and_filters';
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
    private function partTypes(Node\Stmt\Class_ $class, array $names): array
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
