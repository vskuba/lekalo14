# Kinds of design patterns

> The constants of `kind`, a required field of every design pattern; no other value is taken.
> Each is a known pattern under the name its book gives it, so a person or an AI knows how
> it is meant to work; `custom` is for the rare one of our own.

## Our own

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `custom` | Custom | none of the known patterns; the description says what it is for |  |

## Creating objects

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `abstract_factory` | Abstract Factory | creates families of related objects without naming their classes | GoF |
| `builder` | Builder | puts a complex object together step by step | GoF |
| `dependency_injection` | Dependency Injection | hands an object what it needs instead of letting it look for it | Fowler |
| `factory` | Factory | one place that decides which object to create | DDD |
| `factory_method` | Factory Method | a method that subclasses override to choose the class they create | GoF |
| `object_pool` | Object Pool | gives out ready objects and takes them back for the next use | Grand |
| `prototype` | Prototype | creates a new object by copying an existing one | GoF |
| `singleton` | Singleton | allows only one instance and gives access to it | GoF |

## Putting objects together

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `adapter` | Adapter | turns one interface into the one the caller expects | GoF |
| `bridge` | Bridge | separates what is done from how it is done, so both change alone | GoF |
| `composite` | Composite | treats a tree of objects and one object in the same way | GoF |
| `decorator` | Decorator | adds behaviour by wrapping an object in another with the same interface | GoF |
| `facade` | Facade | gives one simple entry to a complex part of the system | GoF |
| `flyweight` | Flyweight | shares the common part of many small objects to save memory | GoF |
| `module` | Module | keeps its own things private and gives out only the chosen ones | Learning Patterns |
| `proxy` | Proxy | stands in for another object and controls access to it | GoF |

## How objects work together

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `blackboard` | Blackboard | several specialists solve one task over shared data | POSA |
| `chain_of_responsibility` | Chain of Responsibility | passes a request along handlers until one takes it | GoF |
| `command` | Command | makes a request an object that can be kept, queued or undone | GoF |
| `intercepting_filter` | Intercepting Filter | a row of filters works before and after the request | J2EE |
| `interpreter` | Interpreter | describes a small language and carries out its sentences | GoF |
| `iterator` | Iterator | walks through a collection without showing how it is stored | GoF |
| `mediator` | Mediator | objects talk through one middle object, not to each other | GoF |
| `memento` | Memento | saves the state of an object so that it can be restored | GoF |
| `message_dispatcher` | Message Dispatcher | takes every message at one entry and hands it to its handlers | EIP |
| `null_object` | Null Object | an object that does nothing stands in place of a missing one | Grand |
| `observer` | Observer | tells everyone who subscribed that something has changed | GoF |
| `provider` | Provider | gives data to every part below it, without handing it through each one | Learning Patterns |
| `publisher_subscriber` | Publisher-Subscriber | senders and receivers know a topic, not each other | POSA |
| `specification` | Specification | a business rule as an object that can be joined with others | DDD |
| `state` | State | an object behaves differently with every state it is in | GoF |
| `strategy` | Strategy | interchangeable ways to do one job, chosen while running | GoF |
| `template_method` | Template Method | the order of the steps is fixed, subclasses fill in some of them | GoF |
| `visitor` | Visitor | adds an operation to many classes without changing them | GoF |

## Business logic

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `aggregate` | Aggregate | objects that change together through one root | DDD |
| `anti_corruption_layer` | Anti-Corruption Layer | translates a foreign model so that it does not leak into ours | DDD |
| `bounded_context` | Bounded Context | a border inside which every word has one meaning | DDD |
| `domain_event` | Domain Event | a fact of the business that others react to | DDD |
| `domain_model` | Domain Model | objects that hold both the data and the rules of the business | PoEAA |
| `domain_service` | Domain Service | a rule of the business that belongs to no single object | DDD |
| `entity` | Entity | an object known by its identity, not by its fields | DDD |
| `service_layer` | Service Layer | the operations of the application, in one layer over the rules | PoEAA |
| `table_module` | Table Module | one object holds the rules for all rows of a table | PoEAA |
| `transaction_script` | Transaction Script | one procedure for one request, from beginning to end | PoEAA |
| `value_object` | Value Object | a small object known by its value, never changed | PoEAA |

## Data and storage

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `active_record` | Active Record | an object is a row of a table and saves itself | PoEAA |
| `association_table_mapping` | Association Table Mapping | keeps a many-to-many link in a table of its own | PoEAA |
| `class_table_inheritance` | Class Table Inheritance | one table for each class of a family | PoEAA |
| `coarse_grained_lock` | Coarse Grained Lock | locks a group of objects with one lock | PoEAA |
| `concrete_table_inheritance` | Concrete Table Inheritance | one table for each class that has objects | PoEAA |
| `data_mapper` | Data Mapper | moves data between objects and tables, neither knows the other | PoEAA |
| `dependent_mapping` | Dependent Mapping | the owner saves its parts, they have no mapper of their own | PoEAA |
| `embedded_value` | Embedded Value | keeps a small object in columns of its owner's table | PoEAA |
| `foreign_key_mapping` | Foreign Key Mapping | keeps a link between objects as a foreign key | PoEAA |
| `identity_field` | Identity Field | keeps the key of the row in the object | PoEAA |
| `identity_map` | Identity Map | loads each row once and returns the same object again | PoEAA |
| `implicit_lock` | Implicit Lock | the framework takes the locks, so nobody forgets them | PoEAA |
| `inheritance_mappers` | Inheritance Mappers | one family of mappers for one family of classes | PoEAA |
| `lazy_load` | Lazy Load | loads the data only when somebody asks for them | PoEAA |
| `metadata_mapping` | Metadata Mapping | describes how objects lie in tables as data, not as code | PoEAA |
| `optimistic_offline_lock` | Optimistic Offline Lock | finds out at saving that somebody changed the same data | PoEAA |
| `pessimistic_offline_lock` | Pessimistic Offline Lock | lets one person at a time edit the data | PoEAA |
| `query_object` | Query Object | a query to the database as an object | PoEAA |
| `record_set` | Record Set | the rows of a query in memory, as a table | PoEAA |
| `repository` | Repository | gives and takes objects like a collection and hides the storage | PoEAA |
| `row_data_gateway` | Row Data Gateway | one object for access to one row | PoEAA |
| `serialized_lob` | Serialized LOB | keeps a graph of objects in one large field | PoEAA |
| `single_table_inheritance` | Single Table Inheritance | one table for a whole family of classes | PoEAA |
| `table_data_gateway` | Table Data Gateway | one object for access to one table | PoEAA |
| `unit_of_work` | Unit of Work | collects the changes and writes them in one go | PoEAA |

## Common parts of an application

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `gateway` | Gateway | wraps access to an outside system in one object | PoEAA |
| `layer_supertype` | Layer Supertype | one parent for all classes of a layer | PoEAA |
| `mapper` | Mapper | links two parts that must not know each other | PoEAA |
| `money` | Money | an amount together with its currency and its rounding | PoEAA |
| `plugin` | Plugin | the class is chosen by the setup, not in the code | PoEAA |
| `registry` | Registry | one known place where things are registered and found | PoEAA |
| `separated_interface` | Separated Interface | the interface lies apart from what carries it out | PoEAA |
| `service_locator` | Service Locator | one object that knows how to get every service | Fowler |
| `service_stub` | Service Stub | a stand-in for an outside service in the tests | PoEAA |
| `special_case` | Special Case | a subclass for one special case instead of checks everywhere | PoEAA |

## Screens and requests

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `application_controller` | Application Controller | one place that decides which screen comes next | PoEAA |
| `client_session_state` | Client Session State | keeps the session on the side of the client | PoEAA |
| `data_transfer_object` | Data Transfer Object | carries data between processes in one piece | PoEAA |
| `database_session_state` | Database Session State | keeps the session in the database | PoEAA |
| `front_controller` | Front Controller | one entry takes all requests | PoEAA |
| `model_view_controller` | Model View Controller | separates the data, the screen and the reaction to a person | PoEAA |
| `model_view_presenter` | Model View Presenter | the presenter holds the logic, the screen only shows | Fowler |
| `page_controller` | Page Controller | one controller for one page or action | PoEAA |
| `presentation_model` | Presentation Model | the state and the logic of a screen without the screen itself | Fowler |
| `remote_facade` | Remote Facade | a coarse interface over fine objects, for calls over the network | PoEAA |
| `server_session_state` | Server Session State | keeps the session on the server | PoEAA |
| `template_view` | Template View | a page with marks that are replaced by data | PoEAA |
| `transform_view` | Transform View | turns data into a page piece by piece | PoEAA |
| `two_step_view` | Two Step View | first the logical page, then its look | PoEAA |

## Architecture

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `broker` | Broker | one part in the middle passes calls between clients and servers | POSA |
| `clean_architecture` | Clean Architecture | the rules are in the centre, all dependencies point inward | Clean |
| `component_configurator` | Component Configurator | parts are added and removed while the program runs | POSA |
| `event_driven_architecture` | Event-Driven Architecture | the parts talk by events | Architecture |
| `hexagonal_architecture` | Hexagonal Architecture | the core talks to the world through ports and adapters | Hexagonal |
| `interceptor` | Interceptor | services are added to a system from outside, at points it offers | POSA |
| `layers` | Layers | layers, each uses only the one below | POSA |
| `microkernel` | Microkernel | a small core and plugins around it | POSA |
| `microservices` | Microservices | small services that are deployed apart | Architecture |
| `onion_architecture` | Onion Architecture | rings around the model, the outer ones know the inner ones | Onion |
| `pipes_and_filters` | Pipes and Filters | data pass through a row of independent steps | POSA |
| `presentation_abstraction_control` | Presentation-Abstraction-Control | a tree of agents, each with its screen, its data and its control | POSA |
| `reflection` | Reflection | the program describes itself and can change that description while running | POSA |
| `space_based_architecture` | Space-Based Architecture | the data live in shared memory, so the database is not the narrow place | Architecture |

## Between systems

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `aggregator` | Aggregator | joins several messages into one | EIP |
| `ambassador` | Ambassador | a helper beside the service makes its calls to the outside | Cloud |
| `api_gateway` | Api Gateway | one entry in front of many services | Microservices |
| `backends_for_frontends` | Backends for Frontends | a server part of its own for each kind of client | Cloud |
| `bulkhead` | Bulkhead | separate resources, so that one failure does not take all | Cloud |
| `cache_aside` | Cache-Aside | looks in the cache first and fills it from the storage | Cloud |
| `circuit_breaker` | Circuit Breaker | stops calling a service that fails, and tries again later | Cloud |
| `claim_check` | Claim Check | sends a ticket in the message and keeps the large data aside | EIP |
| `competing_consumers` | Competing Consumers | several workers take tasks from one queue | EIP |
| `content_based_router` | Content-Based Router | sends a message on by what is in it | EIP |
| `cqrs` | CQRS | one model for writing, another for reading | Cloud |
| `dead_letter_channel` | Dead Letter Channel | a place for messages nobody could process | EIP |
| `event_sourcing` | Event Sourcing | keeps the events, the state is counted from them | Cloud |
| `gateway_routing` | Gateway Routing | one address in front of several services | Cloud |
| `idempotent_receiver` | Idempotent Receiver | the same message twice has the effect of one | EIP |
| `message_channel` | Message Channel | a way by which messages go from one system to another | EIP |
| `message_translator` | Message Translator | turns the message of one system into the form of another | EIP |
| `polling_consumer` | Polling Consumer | asks for new messages by itself, at its own pace | EIP |
| `process_manager` | Process Manager | leads a process of many steps and remembers where it is | EIP |
| `request_reply` | Request-Reply | a request goes one way, its answer comes back another | EIP |
| `retry` | Retry | repeats a call that failed for a moment | Cloud |
| `saga` | Saga | a long transaction of steps, each with a step that takes it back | Cloud |
| `sidecar` | Sidecar | a helper process beside the service | Cloud |
| `splitter` | Splitter | divides one message into several | EIP |
| `strangler_fig` | Strangler Fig | replaces an old system part by part until it is gone | Cloud |
| `transactional_outbox` | Transactional Outbox | writes the message in the same transaction as the data | Microservices |

## Work at the same time

| `kind` | Name | What it is for | Described in |
|---|---|---|---|
| `active_object` | Active Object | calls are queued and done in a thread of the object | POSA |
| `balking` | Balking | does nothing when the object is not ready | Grand |
| `double_checked_locking` | Double-Checked Locking | checks before the lock and again under it | POSA |
| `future` | Future | stands for a result that will come later | Grand |
| `guarded_suspension` | Guarded Suspension | waits until the condition for the work is true | Grand |
| `half_sync_half_async` | Half-Sync/Half-Async | a quick part takes the events, a slow one handles them | POSA |
| `leader_followers` | Leader/Followers | threads take turns to wait for an event and handle it | POSA |
| `monitor_object` | Monitor Object | one method of the object works at a time | POSA |
| `proactor` | Proactor | handles the results of operations that ended by themselves | POSA |
| `producer_consumer` | Producer-Consumer | one side puts work in a queue, the other takes it | Grand |
| `reactor` | Reactor | waits for many events in one thread and calls their handlers | POSA |
| `read_write_lock` | Read Write Lock | many read together, one writes alone | Grand |
| `scheduler` | Scheduler | decides whose turn it is | Grand |
| `thread_specific_storage` | Thread-Specific Storage | every thread has its own copy | POSA |

## The sources

| Short | Source |
|---|---|
| GoF | Gamma, Helm, Johnson, Vlissides, Design Patterns |
| PoEAA | Fowler, Patterns of Enterprise Application Architecture |
| DDD | Evans, Domain-Driven Design |
| POSA | Buschmann and others, Pattern-Oriented Software Architecture |
| EIP | Hohpe, Woolf, Enterprise Integration Patterns |
| Cloud | Microsoft, Cloud Design Patterns |
| Microservices | Richardson, Microservices Patterns |
| Architecture | Richards, Software Architecture Patterns |
| Hexagonal | Cockburn, Hexagonal Architecture |
| Onion | Palermo, The Onion Architecture |
| Clean | Martin, Clean Architecture |
| Fowler | Fowler, articles on martinfowler.com |
| J2EE | Alur, Crupi, Malks, Core J2EE Patterns |
| Grand | Grand, Patterns in Java |
| Learning Patterns | Hallie, Osmani, Learning Patterns (patterns.dev) |
