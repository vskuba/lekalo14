"""C# and .NET."""
import os

import tree_sitter_c_sharp

from ..classes import ClassLanguage
from ..rules import Rules, words


class CSharp(ClassLanguage):
    ending = '.cs'
    signs_name = 'csharp'
    types_of = words('class_declaration:class record_declaration:class struct_declaration:class enum_declaration:class interface_declaration:interface')
    functions = {'method_declaration', 'constructor_declaration', 'operator_declaration', 'conversion_operator_declaration',
                   'destructor_declaration', 'property_declaration', 'indexer_declaration'}
    direct = words('conditional_expression:ternary conditional_access_expression:safe for_statement:loop foreach_statement:loop '
                     'while_statement:loop do_statement:loop as_expression:type is_expression:type typeof_expression:type cast_expression:cast '
                     'catch_clause:failure throw_statement:throw throw_expression:throw finally_clause:finally lambda_expression:closure '
                     'anonymous_method_expression:closure using_statement:context lock_statement:lock object_creation_expression:new '
                     'implicit_object_creation_expression:new await_expression:async yield_statement:generator '
                     'query_expression:collect interpolated_string_expression:text')
    rules = Rules(
            last=r'''
    format (JsonSerializer|JsonConvert|JObject|JToken|XDocument|XmlSerializer)\.\w+
    log (Console|Debug|Trace)\.Write\w*|\w+\.Log(Information|Warning|Error|Debug|Trace|Critical)?
    date (DateTime|DateTimeOffset|TimeSpan|DateOnly|TimeOnly)\.\w+
    wait (Task|Thread)\.(Delay|Sleep)
    random Guid\.NewGuid|\w*[rR]andom\.Next\w*
    calc Math\.\w+|(?i:decimal)\.Round
    secret (SHA\d+|MD5|HMAC\w+|Aes|RSA|RandomNumberGenerator)\.\w+|Convert\.(To|From)Base64String|\w*[tT]okenHandler\.\w+
    file (File|Directory|Path|FileInfo)\.\w+
    remote (?i:\w*http(_?client|_?service)?)\.(Get|Post|Put|Delete|Patch|Send|Http)\w*
    event (?i:\w*(mediator|bus|publisher|endpoint|events?))\.(Publish|Send|Raise|Emit)\w*
    cache (?i:\w*cache)\.(Get|Set|Remove|TryGet|Refresh|Create)\w*
    config (?i:\w*configuration|config)\.(Get\w+|Bind)|Environment\.GetEnvironmentVariable
    thread (Task|Parallel)\.(Run|For|ForEach\w*|Invoke|WhenAll|WhenAny)
    lock (Monitor)\.\w+|(?i:\w*(semaphore|lock)\w*)\.Wait\w*
    regex Regex\.\w+
    cast (Convert|int|long|decimal|double|bool|Enum|Guid|DateTime)\.(Parse|TryParse|To(?!Base64)\w+)
    text (?i:string)\.(Format|Join|Concat)|(?i:\w*builder|sb)\.Append\w*
    guard Against\.\w+|\w+\.ThrowIf\w+
    dynamic Activator\.\w+|Type\.GetType|Assembly\.\w+
    reply Results\.\w+
    link Url\.\w+|(?i:\w*uri_?composer\w*)\.\w+
''', chain=r'''
    store (?i:\w*(repository|repo|db_?context|catalog_?context|context|user_?manager|role_?manager|database))\.(Find|Get|Add|Update|Delete|Remove|List|SaveChanges|ToList|First|Single|Any|Count|Create|Migrate|ExecuteSql|FromSql)\w*
    sql (?i:Query|\w*context)\.(Where|Include|ThenInclude|Select|Join|OrderBy\w*|Skip|Take|AsNoTracking)
''', name=r'''
    collect Select|SelectMany|Where|GroupBy|Aggregate|Any|All|Sum|Distinct|ToDictionary|ToList|ToArray|First(OrDefault)?|Single(OrDefault)?|Skip|Take|Zip|Average|Max|Min
    sort OrderBy|OrderByDescending|ThenBy|ThenByDescending|Sort
    coalesce GetValueOrDefault
    text Split|Trim(Start|End)?|Replace|Substring|ToLower(Invariant)?|ToUpper(Invariant)?|PadLeft|PadRight
    format \w*(FromJson|AsJson|ToJson)\w*
    dynamic GetType|GetProperty|GetProperties|GetMethod
    inject Add(Scoped|Singleton|Transient|DbContext|HttpClient|Mediat[Rr]|AutoMapper)
    route Map(Get|Post|Put|Delete|Patch|ControllerRoute|RazorPages|Controllers)
    rule RuleFor|NotEmpty|NotNull
    config GetConnectionString|GetSection|GetRequiredSection
''', marks=r'''
    route Http(Get|Post|Put|Delete|Patch)|Route
    rule Required|Range|StringLength|MinLength|MaxLength|RegularExpression|EmailAddress|Compare|Display
    access Authorize|AllowAnonymous
    inject Inject|FromServices
''', made=r'''
    thread Thread
    file StreamReader|StreamWriter|FileStream
    random Random
    remote Http(RequestMessage|Client)
    reply \w+(ObjectResult|ViewModelResult)
''')
    replies = {'': {'Ok', 'NotFound', 'BadRequest', 'View', 'PartialView', 'Page', 'Json', 'Created', 'CreatedAtAction', 'NoContent', 'Unauthorized', 'Forbid',
             'RedirectToAction', 'RedirectToPage', 'LocalRedirect', 'Redirect', 'SendAsync', 'SendOkAsync', 'SendNotFoundAsync', 'ViewComponent'}}
    capital_names = True

    def grammar(self):
        return tree_sitter_c_sharp.language()

    def folder(self, folder, files):
        """Test projects and folders ending with Tests hold no logic of the project."""
        rel = os.path.relpath(folder, self.root).replace(os.sep, '/')
        if rel != '.' and (os.path.basename(folder).endswith('Tests') or os.path.basename(folder) == 'Migrations'):
            self.test_folders.add(rel)
        for name in files:
            if name.endswith('.csproj'):
                try:
                    with open(os.path.join(folder, name), encoding='utf8') as f:
                        if 'Microsoft.NET.Test.Sdk' in f.read():
                            self.test_folders.add(rel)
                except OSError:
                    pass

    def file(self, rel):
        if not getattr(self, '_force', False):
            parts = rel.split('/')[:-1]
            if any('/'.join(parts[:i + 1]) in self.test_folders for i in range(len(parts))):
                self.held.append(rel)
                return
        super().file(rel)

    def read(self, dirs):
        self.test_folders, self.held, self._force = set(), [], False
        super().read(dirs)
        if not self.sources and self.held:
            # a project that holds nothing but tests is still read whole
            self._force = True
            for rel in self.held:
                self.file(rel)
            self._force = False
        return self
