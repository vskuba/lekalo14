<?php
// Active Record: an object is a row of a table and saves itself.
// A class of Eloquent (the base carries the save) is a row when no other class extends it; a
// #[ORM\Entity] of Doctrine is a row on its own mark. A project base carries the library base.

class ActiveRecordSign
{
    private const ELOQUENT = ['Illuminate\Database\Eloquent\Model', 'Illuminate\Foundation\Auth\User',
        'Illuminate\Database\Eloquent\Relations\Pivot', 'Laravel\Passkeys\Passkey',
        'Laravel\Sanctum\PersonalAccessToken', 'OwenIt\Auditing\Models\Audit'];

    /** class => [file, line] */
    private array $classes = [];

    public function read(PhpSigns $signs, array $ast, string $file): void
    {
        foreach ($signs->classes() as $class) {
            $this->classes[$class->namespacedName->toString()] = [$file, $class->getStartLine()];
        }
    }

    public function join(PhpSigns $signs, array &$records): void
    {
        $byName = array_flip(array_column($records, 'name'));
        $children = [];
        foreach ($records as $one) {
            foreach ([...($one['ext'] ?? []), ...($one['impl'] ?? [])] as $parent) {
                $children[$parent][] = $one['name'];
            }
        }
        $groups = [];
        foreach ($records as $one) {
            if (($one['kind'] ?? null) !== 'class' || isset($children[$one['name']])) {
                continue; // extended by another class of the project: a base, not a row
            }
            $name = $one['name'];
            if (!empty($one['ar']['entity_mark'])) {
                $groups['Entity'][] = $name;
                continue;
            }
            $queue = [...($one['ext'] ?? [])];
            $seen = [];
            while ($queue) {
                $parent = array_pop($queue);
                if (isset($seen[$parent])) {
                    continue;
                }
                $seen[$parent] = true;
                if (in_array($parent, self::ELOQUENT, true)) {
                    $groups['Eloquent'][] = $name;
                    break;
                }
                if (isset($byName[$parent])) {
                    array_push($queue, ...($records[$byName[$parent]]['ext'] ?? []));
                }
            }
        }
        foreach ($groups as $base => $parts) {
            if (count($parts) < 3) {
                continue;
            }
            sort($parts);
            $first = $parts[0];
            foreach ($parts as $part) {
                if (($this->classes[$part][1] ?? PHP_INT_MAX) < ($this->classes[$first][1] ?? PHP_INT_MAX)) {
                    $first = $part;
                }
            }
            [$file, $line] = $this->classes[$first] ?? [null, 1];
            $records[$byName[$first]]['groups'][] = ['kind' => 'active_record', 'name' => strtr($base, '\\', '.'),
                'file' => $file, 'line' => $line, 'parts' => $parts];
        }
    }
}

return new ActiveRecordSign();
