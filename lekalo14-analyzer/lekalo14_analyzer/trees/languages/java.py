"""Java and Spring."""
import tree_sitter_java

from ..classes import ClassLanguage
from ..rules import Rules, words


class Java(ClassLanguage):
    ending = '.java'
    signs_name = 'java'
    types_of = words('class_declaration:class record_declaration:class enum_declaration:class interface_declaration:interface')
    functions = {'method_declaration', 'constructor_declaration', 'compact_constructor_declaration'}
    direct = words('ternary_expression:ternary for_statement:loop enhanced_for_statement:loop while_statement:loop do_statement:loop '
                     'instanceof_expression:type cast_expression:cast catch_clause:failure throw_statement:throw finally_clause:finally '
                     'lambda_expression:closure method_reference:closure try_with_resources_statement:context synchronized_statement:lock '
                     'object_creation_expression:new')
    rules = Rules(
            last=r'''
    format (?i:\w*mapper|gson|json)\.(read\w*|write\w*|toJson|fromJson|parse\w*|convertValue)
    log (?i:log|logger)\.(info|warn|error|debug|trace)|(out|err)\.print\w*
    date (LocalDate|LocalTime|LocalDateTime|Instant|Duration|Period|ZonedDateTime|OffsetDateTime|ChronoUnit|DateTimeFormatter)\.\w+
    wait (Thread|TimeUnit|SECONDS|MILLISECONDS)\.sleep
    random UUID\.\w+|Math\.random|\w*[rR]andom\.next\w*
    calc Math\.(?!random)\w+|BigDecimal\.\w+
    secret (MessageDigest|Mac|Cipher|KeyGenerator|Base64|Signature)\.\w+|(?i:\w*encoder)\.(encode|matches)
    file (Files|Paths|Path)\.\w+
    remote (?i:\w*(rest_?template|web_?client|http_?client|rest_?client))\.(get|post|put|delete|patch|exchange|send|sendAsync|execute|method)\w*
    event (?i:\w*(publisher|events?|bus))\.(publish|post|send|dispatch)\w*|(?i:\w*template)\.(convertAndSend|send)
    cache (?i:\w*cache)\.(get|put|evict|clear|getIfPresent)|(?i:\w*cache_?manager)\.\w+
    config System\.(getenv|getProperty)|(?i:env|environment)\.\w*[pP]roperty
    thread (?i:\w*(executor|pool|scheduler)\w*)\.(submit|execute|schedule\w*)|CompletableFuture\.(run|supply)Async
    lock (?i:\w*lock)\.(lock|tryLock)
    regex Pattern\.\w+|(?i:\w*matcher)\.(find|group|matches)|\w+\.(replaceAll|replaceFirst|matches)
    cast (Integer|Long|Double|Float|Boolean|Short|Byte|String)\.(valueOf|parse\w+)
    text String\.(format|join)|(?i:\w*builder|sb)\.append
    guard Objects\.requireNonNull|Assert\.\w+|Preconditions\.\w+
    dynamic Class\.forName|(?i:method|field)\.(invoke|get|set)
    link (?i:\w*uri\w*)\.(from\w*|path|queryParam|create|toUriString)
''', chain=r'''
    store (?i:\w*(repository|repo|dao|entity_?manager|jdbc_?template)|owners|em)\.(find|save|delete|persist|merge|remove|flush|query|update|count|exists|get)\w*
    collect (stream|parallelStream|Stream|IntStream)\.(filter|map\w*|flatMap|collect|reduce|forEach|toList|anyMatch|allMatch|noneMatch|distinct|limit|skip|findFirst|sum|count)
''', name=r'''
    coalesce orElse|orElseGet|requireNonNullElse
    sort sort|sorted
    text split|trim|strip|replace|substring|toLowerCase|toUpperCase|formatted|concat
    dynamic getDeclaredMethods?|getDeclaredFields?|getMethod|newInstance
''', marks=r'''
    route (Get|Post|Put|Delete|Patch|Request)Mapping|Path
    rule Valid|Validated|Not(Null|Blank|Empty)|Size|Min|Max|Pattern|Digits|Email|Positive\w*|Past\w*|Future\w*
    inject Autowired|Inject|Resource|Bean
    config Value|ConfigurationProperties|PropertySource
    tx Transactional
    cache Cache(able|Evict|Put)
    access PreAuthorize|PostAuthorize|Secured|RolesAllowed
    thread Async
    event EventListener|KafkaListener|RabbitListener
''', made=r'''
    thread Thread
    reply ModelAndView|ResponseEntity|RedirectView
    file File(InputStream|OutputStream|Reader|Writer)?
    random (Secure)?Random
    calc BigDecimal
''')
    replies = {'ResponseEntity': {'ok', 'status', 'notFound', 'badRequest', 'created', 'noContent'}}
    full_imports = True

    def grammar(self):
        return tree_sitter_java.language()

    def read(self, dirs):
        super().read(dirs)
        if not self.sources and not self.include_test_folders:
            # a project that holds nothing but tests is still read whole
            self.include_test_folders = True
            super().read(dirs)
        return self

    def file(self, rel):
        if '/db/migration/' in rel or rel.startswith('db/migration/'):
            return  # the steps that once changed a database
        super().file(rel)
