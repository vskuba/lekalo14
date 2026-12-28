<?php
// Page Controller: a class whose methods answer the requests of a web framework. The code says so itself:
//   Symfony and FOSRest: #[Route('/shops')] or @Route("/shops") on the class or on a method, or the class extends AbstractController;
//   Symfony without it: controller: App\Controller\ShopController::list in a file of routes;
//   Laravel: Route::get('/shops', [ShopController::class, 'list']) or Route::resource('shops', ShopController::class).
use PhpParser\Node;

class PageControllerSign
{
    private const MARKS = '~^(Symfony\\\\Component\\\\Routing\\\\(Annotation|Attribute)|FOS\\\\RestBundle\\\\Controller\\\\Annotations|Sensio\\\\Bundle\\\\FrameworkExtraBundle\\\\Configuration)\\\\(Route|Get|Post|Put|Patch|Delete|Head|Options)$~';
    private const BASES = ['Symfony\Bundle\FrameworkBundle\Controller\AbstractController', 'Symfony\Bundle\FrameworkBundle\Controller\Controller',
        'Illuminate\Routing\Controller'];
    /** class => [file, line, says it itself, parent] */
    private array $classes = [];
    /** Classes a file of routes names */
    private array $routed = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        foreach ($signs->classes() as $class) {
            $marked = false;
            foreach ([$class, ...$class->getMethods()] as $one) {
                $marked = $marked || array_filter($signs->marksOf($one), fn (string $name) => (bool) preg_match(self::MARKS, $name));
            }
            $this->classes[$class->namespacedName->toString()] = [$file, $class->getStartLine(), $marked, $class->extends?->toString(), $class->isAbstract()];
        }
        foreach ($signs->finder()->findInstanceOf($ast, Node\Expr\StaticCall::class) as $call) {
            if (!$call->class instanceof Node\Name || $call->class->toString() !== 'Illuminate\Support\Facades\Route') {
                continue;
            }
            foreach ($call->getArgs() as $given) {
                foreach ($signs->finder()->findInstanceOf([$given], Node\Expr\ClassConstFetch::class) as $named) {
                    if ($named->class instanceof Node\Name && $named->name instanceof Node\Identifier && $named->name->toString() === 'class') {
                        $this->routed[$named->class->toString()] = true;
                    }
                }
            }
        }
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = array_flip(array_column($records, 'name'));
        foreach ($signs->configs() as $text) {
            preg_match_all('~^\s*(?:controller|_controller):\s*[\'"]?\\\\?([A-Z][\w\\\\]*)~m', $text, $found);
            $this->routed += array_fill_keys($found[1], true);
        }
        $parts = [];
        foreach ($this->classes as $name => [$file, $line, $marked, $parent, $abstract]) {
            for ($seen = []; $parent !== null && isset($this->classes[$parent]) && !isset($seen[$parent]); $parent = $this->classes[$parent][3]) {
                $seen[$parent] = true;
            }
            if (!$abstract && isset($byName[$name]) && ($marked || isset($this->routed[$name]) || in_array($parent, self::BASES, true))) {
                $parts[$name] = [$file, $line];
            }
        }
        if (count($parts) >= 3) {
            asort($parts);
            [$file, $line] = reset($parts);
            $first = array_key_first($parts);
            ksort($parts);
            $records[$byName[$first]]['groups'][] = ['kind' => 'page_controller', 'name' => 'Route', 'file' => $file, 'line' => $line,
                'parts' => array_keys($parts)];
        }
    }
}

return new PageControllerSign();
