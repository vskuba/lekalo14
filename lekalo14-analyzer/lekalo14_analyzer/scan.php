<?php // mechanical facts of a PHP project: classes, decisions, links. Reads only.
$root=$argv[1]; $lib="$root/vendor/nikic/php-parser/lib/PhpParser/";
if(!is_dir($lib)) $lib=getenv('LEKALO14_PHP_VENDOR').'/nikic/php-parser/lib/PhpParser/'; // a project without the parser
spl_autoload_register(function($c) use($lib){ if(str_starts_with($c,'PhpParser\\')){ $f=$lib.str_replace('\\','/',substr($c,10)).'.php'; if(is_file($f)) require $f; }});
error_reporting(E_ALL & ~E_DEPRECATED);
use PhpParser\Node; use PhpParser\NodeTraverser; use PhpParser\NodeVisitorAbstract; use PhpParser\NodeVisitor\NameResolver; use PhpParser\ParserFactory;
$pf=new ParserFactory; $parser=method_exists($pf,'createForNewestSupportedVersion')?$pf->createForNewestSupportedVersion():$pf->create(ParserFactory::PREFER_PHP7);
$CR=[];foreach(json_decode(file_get_contents(__DIR__.'/catalog.json'),true)['list'] as $r)$CR[$r['id']]=$r['find'];
class V extends NodeVisitorAbstract{ public $out=[]; public $file; private $st=[]; private $m=null;
 function n($x){return $x? $x->toString():null;}
 function entityMark(Node $n){ if($n instanceof Node\Stmt\ClassLike){ foreach($n->attrGroups as $g) foreach($g->attrs as $a){ $last=explode('\\',$a->name->toString()); if(end($last)==='Entity') return true; } if($n->getDocComment()&&preg_match('~@ORM\\\\Entity(?![\\w\\\\])~',$n->getDocComment()->getText())) return true; } return false; } function enterNode(Node $n){
  if($n instanceof Node\Stmt\ClassLike && isset($n->name)){ $k=$n instanceof Node\Stmt\Interface_?'interface':($n instanceof Node\Stmt\Trait_?'trait':(($n instanceof Node\Stmt\Class_&&$n->isAbstract())?'abstract':'class'));
   $ext=[];if($n instanceof Node\Stmt\Class_&&$n->extends)$ext[]=$this->n($n->extends); if($n instanceof Node\Stmt\Interface_)foreach($n->extends as $e)$ext[]=$this->n($e);
   $imp=[];if(isset($n->implements))foreach($n->implements as $e)$imp[]=$this->n($e);
   $this->st[]=['name'=>$n->namespacedName?$n->namespacedName->toString():$n->name->toString(),'kind'=>$k,'file'=>$this->file,'ext'=>$ext,'impl'=>$imp,'lines'=>$n->getEndLine()-$n->getStartLine()+1,'dec'=>0,'uses'=>[],'ctor'=>[],'new'=>[],'methods'=>[],'crit'=>[],'span'=>[],'hits'=>[],'ar'=>['self_write'=>false,'entity_mark'=>$this->entityMark($n)]];return; }
  $i=count($this->st)-1; if($i<0)return; $c=&$this->st[$i];
  if($n instanceof Node\Expr\MethodCall&&$n->name instanceof Node\Identifier){$nm=strtolower($n->name->toString());
   if(($n->var instanceof Node\Expr\Variable&&$n->var->name==='this'&&in_array($nm,['save','delete','update','forcedelete'],true))
    ||(($n->args[0]??null) instanceof Node\Arg&&$n->args[0]->value instanceof Node\Expr\Variable&&$n->args[0]->value->name==='this'&&in_array($nm,['persist','merge'],true)))
    $c['ar']['self_write']=true;}
  if($n instanceof Node\Stmt\ClassMethod){$this->m=$n->name->toString();$c['methods'][$this->m]=0;$c['span'][$this->m]=[$n->getStartLine(),$n->getEndLine()]; if($this->m==='__construct')foreach($n->params as $p){$t=$p->type;if($t instanceof Node\NullableType)$t=$t->type;if($t instanceof Node\Name)$c['ctor'][]=$t->toString();}}
  if($n instanceof Node\Expr\New_&&$n->class instanceof Node\Name)$c['new'][]=$n->class->toString();
  if($n instanceof Node\Name\FullyQualified||($n instanceof Node\Name&&$n->isFullyQualified()))$c['uses'][$n->toString()]=($c['uses'][$n->toString()]??0)+1;
  global $CR; $S='PhpParser\Node\Stmt\\';$X='PhpParser\Node\Expr\\'; $q=[]; $is=fn(string ...$a)=>array_reduce($a,fn($s,$x)=>$s||$n instanceof $x,false);
  if($is($S.'If_',$S.'ElseIf_')){ $f=$n->stmts[0]??null; $th=$f instanceof Node\Stmt\Throw_||($f instanceof Node\Stmt\Expression&&$f->expr instanceof Node\Expr\Throw_); $q[]=$th?'guard':'if'; }
  if(($n instanceof Node\Stmt\Case_&&$n->cond)||($n instanceof Node\MatchArm&&$n->conds))$q[]='case';
  if($is($X.'Ternary'))$q[]='ternary'; if($is($X.'BinaryOp\Coalesce',$X.'AssignOp\Coalesce'))$q[]='coalesce';
  if($is($X.'BinaryOp\BooleanAnd',$X.'BinaryOp\BooleanOr'))$q[]='logic'; if($is($X.'Instanceof_'))$q[]='type';
  if($is($X.'NullsafeMethodCall',$X.'NullsafePropertyFetch'))$q[]='safe';
  if($is($S.'Foreach_',$S.'For_',$S.'While_',$S.'Do_'))$q[]='loop'; if($is($X.'Yield_',$X.'YieldFrom'))$q[]='generator';
  if($is($X.'Cast'))$q[]='cast'; if($is($X.'BinaryOp\Mul',$X.'BinaryOp\Div',$X.'BinaryOp\Plus',$X.'BinaryOp\Minus'))$q[]='calc';
  if($is($S.'Catch_'))$q[]='failure'; if($is($S.'Throw_',$X.'Throw_'))$q[]='throw'; if($is($S.'Finally_'))$q[]='finally';
  if($is($X.'Closure',$X.'ArrowFunction'))$q[]='closure'; if($is($X.'StaticCall')&&!($n->class instanceof Node\Name&&in_array($n->class->toString(),['parent','self','static'])))$q[]='static';
  if($is($S.'ClassMethod')&&$n->attrGroups)$q[]='mark';
  if(($is($X.'MethodCall',$X.'StaticCall',$X.'PropertyFetch')&&$n->name instanceof Node\Expr)||($is($X.'New_')&&$n->class instanceof Node\Expr))$q[]='dynamic';
  if($is($X.'MethodCall')&&$n->var instanceof Node\Expr\Variable&&$n->var->name==='this'&&$n->name instanceof Node\Identifier&&$n->name->toString()===$this->m)$q[]='recursion';
  if($is($X.'Assign')&&$n->var instanceof Node\Expr\PropertyFetch&&$n->var->var instanceof Node\Expr\Variable&&$n->var->var->name==='this'&&$this->m!=='__construct')$q[]='state';
  if($is($X.'Array_')){ $w=0; foreach($n->items as $it)if($it&&$it->key&&!($it->key instanceof Node\Scalar\LNumber))$w++; if($w>=3)$q[]='map'; }
  if($is($X.'New_')&&$n->class instanceof Node\Name)foreach($CR as $id=>$r)if(isset($r['new'])&&preg_match('~'.$r['new'].'~',$n->class->getLast())&&!($id==='new'&&str_ends_with($n->class->getLast(),'Exception')))$q[]=$id;
  if($is($X.'New_')&&$n->class instanceof Node\Name)foreach($CR as $id=>$r)if(isset($r['full'])&&preg_match('~'.$r['full'].'~',$n->class->toString()))$q[]=$id;
  if($is($S.'ClassMethod')&&(array_filter($n->attrGroups,fn($g)=>str_ends_with($g->attrs[0]->name->toString(),'Route'))||($n->getDocComment()&&preg_match('~@Route\b~',$n->getDocComment()->getText()))))$q[]='route';
  foreach($q as $k)$this->hit($k,$n->getStartLine());
  $kind=null;$name=null;
  if($n instanceof Node\Expr\FuncCall&&$n->name instanceof Node\Name){$kind='functions';$name=$n->name->getLast();}
  elseif(($n instanceof Node\Expr\MethodCall||$n instanceof Node\Expr\NullsafeMethodCall||$n instanceof Node\Expr\StaticCall)&&$n->name instanceof Node\Identifier){$kind='calls';$name=$n->name->toString();}
  elseif($n instanceof Node\Expr\ClassConstFetch&&$n->class instanceof Node\Name&&$n->name instanceof Node\Identifier){$kind='constants';$name=$n->class->getLast().'::'.$n->name->toString();}
  if($kind)foreach($CR as $id=>$r)if(isset($r[$kind])&&preg_match('~'.$r[$kind].'~',$name))$this->hit($id,$n->getStartLine());
 }
 function hit($k,$l){ $c=&$this->st[count($this->st)-1]; if($this->m===null)return; $m=$this->m; $c['hits'][$m][]=[$k,$l]; $c['dec']++; $c['methods'][$m]=($c['methods'][$m]??0)+1; $c['crit'][$m][$k]=($c['crit'][$m][$k]??0)+1; }
 function leaveNode(Node $n){ if($n instanceof Node\Stmt\ClassMethod)$this->m=null; if($n instanceof Node\Stmt\ClassLike&&isset($n->name)&&$this->st)$this->out[]=array_pop($this->st); }
}
require __DIR__.'/signs_php.php'; $signs=new PhpSigns($root);
$res=[];$bad=[];$files=0;
// no logic of the project: tests, folders composer.json loads only for development, and the steps that once changed a database
$own=json_decode((string)@file_get_contents("$root/composer.json"),true)?:[]; $loaded=fn($k)=>array_map(fn($p)=>trim(preg_replace('~^\./~','',$p),'/'),array_merge([],...array_map(fn($p)=>(array)$p,array_values(array_merge($own[$k]['psr-4']??[],$own[$k]['psr-0']??[],['classmap'=>$own[$k]['classmap']??[]])))));
$dev=array_filter(array_diff($loaded('autoload-dev'),$loaded('autoload')),'strlen');
$other=fn($p)=>preg_match('~(^|/)[Tt]ests?/~',$p)&&!preg_match('~^src/~',$p)||array_filter($dev,fn($d)=>str_starts_with($p,"$d/"));
$migrates=fn($v)=>$v->out&&!array_filter($v->out,fn($c)=>!array_intersect($c['ext'],['Doctrine\Migrations\AbstractMigration','Doctrine\DBAL\Migrations\AbstractMigration','Illuminate\Database\Migrations\Migration']));
foreach(array_slice($argv,3) as $dir){ $it=new RecursiveIteratorIterator(new RecursiveDirectoryIterator("$root/$dir",FilesystemIterator::SKIP_DOTS));
 foreach($it as $f){ $p=$f->getPathname(); if(!str_ends_with($p,'.php')||preg_match('~/(vendor|var|node_modules)/~',substr($p,strlen($root)))||$other(preg_replace('~^(\./)+~','',substr($p,strlen($root)+1))))continue; $files++;
  try{$ast=$parser->parse(file_get_contents($p));$t=new NodeTraverser;$t->addVisitor(new NameResolver);$ast=$t->traverse($ast);$v=new V;$v->file=substr($p,strlen($root)+1);$t2=new NodeTraverser;$t2->addVisitor($v);$t2->traverse($ast);if($migrates($v)){$files--;continue;}$signs->read($ast,$v->file);foreach($v->out as $o)$res[]=$o;}catch(Throwable $e){$bad[]=substr($p,strlen($root)+1).': '.$e->getMessage();}
 }}
$signs->join($res);
file_put_contents($argv[2],json_encode($res,JSON_UNESCAPED_SLASHES|JSON_INVALID_UTF8_SUBSTITUTE|JSON_THROW_ON_ERROR)); echo "$files files, ".count($res)." classes, bad ".count($bad)."\n".implode("\n",array_slice($bad,0,5))."\n";
