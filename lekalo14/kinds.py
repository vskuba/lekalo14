"""The known design patterns a `kind` may name: where each is described and what it is for."""
from __future__ import annotations

CUSTOM = "custom"

# The names are the ones their books give them. A word people use, but no catalogue defines, stays out.
SOURCES = {
    "GoF": "Gamma, Helm, Johnson, Vlissides, Design Patterns",
    "PoEAA": "Fowler, Patterns of Enterprise Application Architecture",
    "DDD": "Evans, Domain-Driven Design",
    "POSA": "Buschmann and others, Pattern-Oriented Software Architecture",
    "EIP": "Hohpe, Woolf, Enterprise Integration Patterns",
    "Cloud": "Microsoft, Cloud Design Patterns",
    "Microservices": "Richardson, Microservices Patterns",
    "Architecture": "Richards, Software Architecture Patterns",
    "Hexagonal": "Cockburn, Hexagonal Architecture",
    "Onion": "Palermo, The Onion Architecture",
    "Clean": "Martin, Clean Architecture",
    "Fowler": "Fowler, articles on martinfowler.com",
    "J2EE": "Alur, Crupi, Malks, Core J2EE Patterns",
    "Grand": "Grand, Patterns in Java",
    "Learning Patterns": "Hallie, Osmani, Learning Patterns (patterns.dev)",
}

KINDS: dict[str, dict[str, tuple[str, str]]] = {
    "Our own": {
        CUSTOM: ("", "none of the known patterns; the description says what it is for"),
    },
    "Creating objects": {
        "abstract_factory": ("GoF", "creates families of related objects without naming their classes"),
        "builder": ("GoF", "puts a complex object together step by step"),
        "dependency_injection": ("Fowler", "hands an object what it needs instead of letting it look for it"),
        "factory": ("DDD", "one place that decides which object to create"),
        "factory_method": ("GoF", "a method that subclasses override to choose the class they create"),
        "object_pool": ("Grand", "gives out ready objects and takes them back for the next use"),
        "prototype": ("GoF", "creates a new object by copying an existing one"),
        "singleton": ("GoF", "allows only one instance and gives access to it"),
    },
    "Putting objects together": {
        "adapter": ("GoF", "turns one interface into the one the caller expects"),
        "bridge": ("GoF", "separates what is done from how it is done, so both change alone"),
        "composite": ("GoF", "treats a tree of objects and one object in the same way"),
        "decorator": ("GoF", "adds behaviour by wrapping an object in another with the same interface"),
        "facade": ("GoF", "gives one simple entry to a complex part of the system"),
        "flyweight": ("GoF", "shares the common part of many small objects to save memory"),
        "module": ("Learning Patterns", "keeps its own things private and gives out only the chosen ones"),
        "proxy": ("GoF", "stands in for another object and controls access to it"),
    },
    "How objects work together": {
        "blackboard": ("POSA", "several specialists solve one task over shared data"),
        "chain_of_responsibility": ("GoF", "passes a request along handlers until one takes it"),
        "command": ("GoF", "makes a request an object that can be kept, queued or undone"),
        "intercepting_filter": ("J2EE", "a row of filters works before and after the request"),
        "interpreter": ("GoF", "describes a small language and carries out its sentences"),
        "iterator": ("GoF", "walks through a collection without showing how it is stored"),
        "mediator": ("GoF", "objects talk through one middle object, not to each other"),
        "memento": ("GoF", "saves the state of an object so that it can be restored"),
        "message_dispatcher": ("EIP", "takes every message at one entry and hands it to its handlers"),
        "null_object": ("Grand", "an object that does nothing stands in place of a missing one"),
        "observer": ("GoF", "tells everyone who subscribed that something has changed"),
        "provider": ("Learning Patterns", "gives data to every part below it, without handing it through each one"),
        "publisher_subscriber": ("POSA", "senders and receivers know a topic, not each other"),
        "specification": ("DDD", "a business rule as an object that can be joined with others"),
        "state": ("GoF", "an object behaves differently with every state it is in"),
        "strategy": ("GoF", "interchangeable ways to do one job, chosen while running"),
        "template_method": ("GoF", "the order of the steps is fixed, subclasses fill in some of them"),
        "visitor": ("GoF", "adds an operation to many classes without changing them"),
    },
    "Business logic": {
        "aggregate": ("DDD", "objects that change together through one root"),
        "anti_corruption_layer": ("DDD", "translates a foreign model so that it does not leak into ours"),
        "bounded_context": ("DDD", "a border inside which every word has one meaning"),
        "domain_event": ("DDD", "a fact of the business that others react to"),
        "domain_model": ("PoEAA", "objects that hold both the data and the rules of the business"),
        "domain_service": ("DDD", "a rule of the business that belongs to no single object"),
        "entity": ("DDD", "an object known by its identity, not by its fields"),
        "service_layer": ("PoEAA", "the operations of the application, in one layer over the rules"),
        "table_module": ("PoEAA", "one object holds the rules for all rows of a table"),
        "transaction_script": ("PoEAA", "one procedure for one request, from beginning to end"),
        "value_object": ("PoEAA", "a small object known by its value, never changed"),
    },
    "Data and storage": {
        "active_record": ("PoEAA", "an object is a row of a table and saves itself"),
        "association_table_mapping": ("PoEAA", "keeps a many-to-many link in a table of its own"),
        "class_table_inheritance": ("PoEAA", "one table for each class of a family"),
        "coarse_grained_lock": ("PoEAA", "locks a group of objects with one lock"),
        "concrete_table_inheritance": ("PoEAA", "one table for each class that has objects"),
        "data_mapper": ("PoEAA", "moves data between objects and tables, neither knows the other"),
        "dependent_mapping": ("PoEAA", "the owner saves its parts, they have no mapper of their own"),
        "embedded_value": ("PoEAA", "keeps a small object in columns of its owner's table"),
        "foreign_key_mapping": ("PoEAA", "keeps a link between objects as a foreign key"),
        "identity_field": ("PoEAA", "keeps the key of the row in the object"),
        "identity_map": ("PoEAA", "loads each row once and returns the same object again"),
        "implicit_lock": ("PoEAA", "the framework takes the locks, so nobody forgets them"),
        "inheritance_mappers": ("PoEAA", "one family of mappers for one family of classes"),
        "lazy_load": ("PoEAA", "loads the data only when somebody asks for them"),
        "metadata_mapping": ("PoEAA", "describes how objects lie in tables as data, not as code"),
        "optimistic_offline_lock": ("PoEAA", "finds out at saving that somebody changed the same data"),
        "pessimistic_offline_lock": ("PoEAA", "lets one person at a time edit the data"),
        "query_object": ("PoEAA", "a query to the database as an object"),
        "record_set": ("PoEAA", "the rows of a query in memory, as a table"),
        "repository": ("PoEAA", "gives and takes objects like a collection and hides the storage"),
        "row_data_gateway": ("PoEAA", "one object for access to one row"),
        "serialized_lob": ("PoEAA", "keeps a graph of objects in one large field"),
        "single_table_inheritance": ("PoEAA", "one table for a whole family of classes"),
        "table_data_gateway": ("PoEAA", "one object for access to one table"),
        "unit_of_work": ("PoEAA", "collects the changes and writes them in one go"),
    },
    "Common parts of an application": {
        "gateway": ("PoEAA", "wraps access to an outside system in one object"),
        "layer_supertype": ("PoEAA", "one parent for all classes of a layer"),
        "mapper": ("PoEAA", "links two parts that must not know each other"),
        "money": ("PoEAA", "an amount together with its currency and its rounding"),
        "plugin": ("PoEAA", "the class is chosen by the setup, not in the code"),
        "registry": ("PoEAA", "one known place where things are registered and found"),
        "separated_interface": ("PoEAA", "the interface lies apart from what carries it out"),
        "service_locator": ("Fowler", "one object that knows how to get every service"),
        "service_stub": ("PoEAA", "a stand-in for an outside service in the tests"),
        "special_case": ("PoEAA", "a subclass for one special case instead of checks everywhere"),
    },
    "Screens and requests": {
        "application_controller": ("PoEAA", "one place that decides which screen comes next"),
        "client_session_state": ("PoEAA", "keeps the session on the side of the client"),
        "data_transfer_object": ("PoEAA", "carries data between processes in one piece"),
        "database_session_state": ("PoEAA", "keeps the session in the database"),
        "front_controller": ("PoEAA", "one entry takes all requests"),
        "model_view_controller": ("PoEAA", "separates the data, the screen and the reaction to a person"),
        "model_view_presenter": ("Fowler", "the presenter holds the logic, the screen only shows"),
        "page_controller": ("PoEAA", "one controller for one page or action"),
        "presentation_model": ("Fowler", "the state and the logic of a screen without the screen itself"),
        "remote_facade": ("PoEAA", "a coarse interface over fine objects, for calls over the network"),
        "server_session_state": ("PoEAA", "keeps the session on the server"),
        "template_view": ("PoEAA", "a page with marks that are replaced by data"),
        "transform_view": ("PoEAA", "turns data into a page piece by piece"),
        "two_step_view": ("PoEAA", "first the logical page, then its look"),
    },
    "Architecture": {
        "broker": ("POSA", "one part in the middle passes calls between clients and servers"),
        "clean_architecture": ("Clean", "the rules are in the centre, all dependencies point inward"),
        "component_configurator": ("POSA", "parts are added and removed while the program runs"),
        "event_driven_architecture": ("Architecture", "the parts talk by events"),
        "hexagonal_architecture": ("Hexagonal", "the core talks to the world through ports and adapters"),
        "interceptor": ("POSA", "services are added to a system from outside, at points it offers"),
        "layers": ("POSA", "layers, each uses only the one below"),
        "microkernel": ("POSA", "a small core and plugins around it"),
        "microservices": ("Architecture", "small services that are deployed apart"),
        "onion_architecture": ("Onion", "rings around the model, the outer ones know the inner ones"),
        "pipes_and_filters": ("POSA", "data pass through a row of independent steps"),
        "presentation_abstraction_control": ("POSA", "a tree of agents, each with its screen, its data and its control"),
        "reflection": ("POSA", "the program describes itself and can change that description while running"),
        "space_based_architecture": ("Architecture", "the data live in shared memory, so the database is not the narrow place"),
    },
    "Between systems": {
        "aggregator": ("EIP", "joins several messages into one"),
        "ambassador": ("Cloud", "a helper beside the service makes its calls to the outside"),
        "api_gateway": ("Microservices", "one entry in front of many services"),
        "backends_for_frontends": ("Cloud", "a server part of its own for each kind of client"),
        "bulkhead": ("Cloud", "separate resources, so that one failure does not take all"),
        "cache_aside": ("Cloud", "looks in the cache first and fills it from the storage"),
        "circuit_breaker": ("Cloud", "stops calling a service that fails, and tries again later"),
        "claim_check": ("EIP", "sends a ticket in the message and keeps the large data aside"),
        "competing_consumers": ("EIP", "several workers take tasks from one queue"),
        "content_based_router": ("EIP", "sends a message on by what is in it"),
        "cqrs": ("Cloud", "one model for writing, another for reading"),
        "dead_letter_channel": ("EIP", "a place for messages nobody could process"),
        "event_sourcing": ("Cloud", "keeps the events, the state is counted from them"),
        "gateway_routing": ("Cloud", "one address in front of several services"),
        "idempotent_receiver": ("EIP", "the same message twice has the effect of one"),
        "message_channel": ("EIP", "a way by which messages go from one system to another"),
        "message_translator": ("EIP", "turns the message of one system into the form of another"),
        "polling_consumer": ("EIP", "asks for new messages by itself, at its own pace"),
        "process_manager": ("EIP", "leads a process of many steps and remembers where it is"),
        "request_reply": ("EIP", "a request goes one way, its answer comes back another"),
        "retry": ("Cloud", "repeats a call that failed for a moment"),
        "saga": ("Cloud", "a long transaction of steps, each with a step that takes it back"),
        "sidecar": ("Cloud", "a helper process beside the service"),
        "splitter": ("EIP", "divides one message into several"),
        "strangler_fig": ("Cloud", "replaces an old system part by part until it is gone"),
        "transactional_outbox": ("Microservices", "writes the message in the same transaction as the data"),
    },
    "Work at the same time": {
        "active_object": ("POSA", "calls are queued and done in a thread of the object"),
        "balking": ("Grand", "does nothing when the object is not ready"),
        "double_checked_locking": ("POSA", "checks before the lock and again under it"),
        "future": ("Grand", "stands for a result that will come later"),
        "guarded_suspension": ("Grand", "waits until the condition for the work is true"),
        "half_sync_half_async": ("POSA", "a quick part takes the events, a slow one handles them"),
        "leader_followers": ("POSA", "threads take turns to wait for an event and handle it"),
        "monitor_object": ("POSA", "one method of the object works at a time"),
        "proactor": ("POSA", "handles the results of operations that ended by themselves"),
        "producer_consumer": ("Grand", "one side puts work in a queue, the other takes it"),
        "reactor": ("POSA", "waits for many events in one thread and calls their handlers"),
        "read_write_lock": ("Grand", "many read together, one writes alone"),
        "scheduler": ("Grand", "decides whose turn it is"),
        "thread_specific_storage": ("POSA", "every thread has its own copy"),
    },
}

# The names their books write in another way than word by word.
_TITLES = {
    "anti_corruption_layer": "Anti-Corruption Layer",
    "cache_aside": "Cache-Aside",
    "content_based_router": "Content-Based Router",
    "cqrs": "CQRS",
    "double_checked_locking": "Double-Checked Locking",
    "event_driven_architecture": "Event-Driven Architecture",
    "half_sync_half_async": "Half-Sync/Half-Async",
    "leader_followers": "Leader/Followers",
    "presentation_abstraction_control": "Presentation-Abstraction-Control",
    "producer_consumer": "Producer-Consumer",
    "publisher_subscriber": "Publisher-Subscriber",
    "request_reply": "Request-Reply",
    "serialized_lob": "Serialized LOB",
    "space_based_architecture": "Space-Based Architecture",
    "thread_specific_storage": "Thread-Specific Storage",
}

# The participants, under the names their books give them. A pattern that is not here has one: itself.
_ROLES = {
    "abstract_factory": "AbstractFactory ConcreteFactory AbstractProduct ConcreteProduct Client",
    "active_object": "Proxy MethodRequest ActivationList Scheduler Servant Future",
    "adapter": "Target Adapter Adaptee Client",
    "aggregate": "Aggregate AggregateRoot",
    "blackboard": "Blackboard KnowledgeSource Control",
    "bridge": "Abstraction RefinedAbstraction Implementor ConcreteImplementor",
    "broker": "Broker Client Server Bridge ClientSideProxy ServerSideProxy",
    "builder": "Builder ConcreteBuilder Director Product",
    "chain_of_responsibility": "Handler ConcreteHandler Client",
    "command": "Command ConcreteCommand Invoker Receiver Client",
    "component_configurator": "Component ConcreteComponent ComponentConfigurator ComponentRepository",
    "composite": "Component Composite Leaf Client",
    "cqrs": "CQRS",
    "data_transfer_object": "DataTransferObject Assembler",
    "decorator": "Component ConcreteComponent Decorator ConcreteDecorator",
    "facade": "Facade SubsystemClass",
    "factory_method": "Creator ConcreteCreator Product ConcreteProduct",
    "flyweight": "Flyweight ConcreteFlyweight UnsharedConcreteFlyweight FlyweightFactory Client",
    "front_controller": "Handler AbstractCommand ConcreteCommand",
    "hexagonal_architecture": "Application Port Adapter",
    "intercepting_filter": "FilterManager FilterChain Filter Target Client",
    "interpreter": "AbstractExpression TerminalExpression NonterminalExpression Context Client",
    "iterator": "Iterator ConcreteIterator Aggregate ConcreteAggregate",
    "layers": "Layer",
    "mediator": "Mediator ConcreteMediator Colleague",
    "memento": "Memento Originator Caretaker",
    "message_dispatcher": "Dispatcher Performer",
    "microkernel": "Microkernel InternalServer ExternalServer Adapter Client",
    "model_view_controller": "Model View Controller",
    "model_view_presenter": "Model View Presenter",
    "monitor_object": "MonitorObject SynchronizedMethod MonitorLock MonitorCondition",
    "null_object": "AbstractObject RealObject NullObject Client",
    "observer": "Subject ConcreteSubject Observer ConcreteObserver",
    "pipes_and_filters": "Pipe Filter DataSource DataSink",
    "presentation_abstraction_control": "Presentation Abstraction Control",
    "producer_consumer": "Producer Queue Consumer",
    "prototype": "Prototype ConcretePrototype Client",
    "provider": "Provider Consumer",
    "proxy": "Subject Proxy RealSubject",
    "publisher_subscriber": "Publisher Subscriber",
    "reactor": "Reactor Handle SynchronousEventDemultiplexer EventHandler ConcreteEventHandler",
    "reflection": "BaseLevel MetaLevel MetaobjectProtocol",
    "serialized_lob": "SerializedLOB",
    "state": "Context State ConcreteState",
    "strategy": "Context Strategy ConcreteStrategy",
    "template_method": "AbstractClass ConcreteClass",
    "visitor": "Visitor ConcreteVisitor Element ConcreteElement ObjectStructure",
}

PURPOSE = {name: purpose for group in KINDS.values() for name, (_source, purpose) in group.items()}


def kind_title(kind: str) -> str:
    """The name of a known pattern as its book writes it: chain_of_responsibility, Chain of Responsibility."""
    words = [word if word in ("of", "and", "for") else word.capitalize() for word in kind.split("_")]
    return _TITLES.get(kind, " ".join(words))


def kind_roles(kind: str) -> tuple[str, ...]:
    """The roles a file may have in a known pattern, constants; `custom` has none, no book names them."""
    if kind == CUSTOM:
        return ()
    return tuple(_ROLES.get(kind, "".join(word.capitalize() for word in kind.split("_"))).split())


def kinds_page() -> str:
    """The page docs/design_pattern_kinds.md, written from the list above."""
    head = ("# Kinds of design patterns\n\n"
            "> The constants of `kind`, a required field of every design pattern; no other value is taken.\n"
            "> Each is a known pattern under the name its book gives it, so a person or an AI knows how\n"
            "> it is meant to work; `custom` is for the rare one of our own. A role is a word that may\n"
            "> stand beside a pattern of the list: `- payment_proxy: Proxy`.\n")
    parts = [f"\n## {title}\n\n| `kind` | Name | What it is for | Roles | Described in |\n|---|---|---|---|---|\n"
             + "".join(f"| `{name}` | {kind_title(name)} | {purpose} | {', '.join(kind_roles(name))} | {source} |\n" for name, (source, purpose) in group.items())
             for title, group in KINDS.items()]
    books = "".join(f"| {name} | {book} |\n" for name, book in SOURCES.items())
    return head + "".join(parts) + "\n## The sources\n\n| Short | Source |\n|---|---|\n" + books
