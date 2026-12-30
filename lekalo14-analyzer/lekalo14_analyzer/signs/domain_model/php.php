<?php
// Domain Model: classes that keep the data of the project together with its rules. Doctrine names them itself:
// #[ORM\Entity] or @ORM\Entity on the class, also #[ORM\Embeddable] and the documents of the ODM.

class DomainModelSign
{
    private const MARKS = '~^Doctrine\\\\(ORM\\\\Mapping|ODM\\\\\w+\\\\Mapping\\\\Annotations)\\\\(Entity|Embeddable|MappedSuperclass|Document|EmbeddedDocument)$~';
    /** class => [file, line] */
    private array $classes = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        foreach ($signs->classes() as $class) {
            if (array_filter($signs->marksOf($class), fn (string $name) => (bool) preg_match(self::MARKS, $name))) {
                $this->classes[$class->namespacedName->toString()] = [$file, $class->getStartLine()];
            }
        }
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = array_flip(array_column($records, 'name'));
        $parts = array_intersect_key($this->classes, $byName);
        if (count($parts) >= 3) {
            asort($parts);
            [$file, $line] = reset($parts);
            $first = array_key_first($parts);
            ksort($parts);
            $records[$byName[$first]]['groups'][] = ['kind' => 'domain_model', 'name' => 'Entity', 'file' => $file, 'line' => $line,
                'parts' => array_keys($parts)];
        }
    }
}

return new DomainModelSign();
