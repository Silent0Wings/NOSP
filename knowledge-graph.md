# Knowledge Graph: DSL-Driven Structural Code Generation System

This document maintains the evolving understanding of the NOSP project—its architecture, goals, conventions, and the reasoning behind key design decisions. It serves as the shared memory that persists across development sessions.

## Core Vision

NOSP is a code generation system that operates at a higher level of abstraction than traditional programming. Instead of writing code line-by-line, users define the structure and behavior of their software through a specialized DSL (Domain-Specific Language), and the system generates complete, idiomatic implementations.

The fundamental insight driving this project is that most code follows predictable structural patterns. By capturing these patterns in a formal language, we can automate the mechanical aspects of software construction while preserving the creative and logical decisions that make each application unique.

## Architectural Understanding

### The Layer Cake

The system is organized as a series of layers, each building upon the one below it. This architecture creates a clear separation of concerns while allowing each layer to evolve independently.

**Layer 1: DSL Foundation** forms the bedrock. The three core DSLs—Entity, Service, and API—together define the complete skeleton of an application. They establish the vocabulary and grammar that all higher layers must respect.

**Layer 2: Code Generation** transforms DSL specifications into executable code. Each generator reads one or more DSL inputs and produces files in the target language. The generators are designed to be deterministic: the same DSL input always produces the same code output.

**Layer 3: Blueprint Orchestration** coordinates multiple generators to produce a complete application. A blueprint is essentially a recipe that specifies which generators to run, in what order, and with what configuration. The Node.js blueprint is the primary reference implementation, but the architecture supports blueprints for any language or framework.

**Layer 4: CLI Interface** provides the human-facing entry point. It reads DSL files, validates them, orchestrates the generation process, and presents results to the user.

### Data Flow

When a user runs `nosp generate`, the following sequence unfolds:

1. The CLI reads and parses all DSL files in the project directory
2. Parsed DSL structures are validated for consistency and completeness
3. The blueprint engine determines which generators to invoke
4. Each generator receives its relevant DSL inputs and produces output files
5. Generated files are written to the target directory
6. The CLI reports what was generated and any warnings encountered

This flow is intentionally linear and predictable. There are no hidden dependencies, no circular references, and no side effects beyond file creation.

## Design Decisions and Rationale

### Why a Custom DSL?

The decision to create a custom DSL rather than using an existing specification format (JSON Schema, OpenAPI, Protocol Buffers, etc.) was driven by several factors:

**Expressiveness**: The DSL must capture not just data structures but also behavioral patterns—validation rules, access control, service orchestration, and API routing. Existing formats excel at one dimension but struggle to encompass all of them coherently.

**Readability**: DSL files are authored by humans and must be intuitive to read and write. The syntax prioritizes clarity over terseness, using meaningful keywords and a consistent structure that mirrors how developers think about their systems.

**Composability**: DSL files must be composable—entities defined in one file can be referenced in services defined in another. This requires a unified namespace and a clear resolution strategy for cross-file references.

**Extensibility**: The DSL must accommodate future extensions without breaking existing specifications. The annotation system (`@`) provides a mechanism for adding metadata and directives that don't fit the core syntax.

### Why TypeScript as the Generator Language?

TypeScript was chosen for implementing the generators for several reasons:

**Type Safety**: The generator code itself benefits from TypeScript's type system, reducing bugs in the generation logic. When a generator references a DSL structure, TypeScript ensures the access is valid.

**Ecosystem**: The JavaScript/TypeScript ecosystem provides excellent tooling for parsing, AST manipulation, and code generation—capabilities that are essential for building robust generators.

**Target Alignment**: Since one of the primary targets is Node.js/TypeScript applications, using TypeScript for the generators creates a natural alignment between the generation system and its output.

### Why Blueprint-Based Orchestration?

The blueprint system separates the "what to generate" from the "how to generate it." This separation provides several benefits:

**Multiple Targets**: Different blueprints can produce different application architectures from the same DSL input. A single set of entity definitions could generate a REST API, a GraphQL API, or a gRPC service, depending on which blueprint is used.

**Incremental Adoption**: Users can start with a minimal blueprint and gradually add more generators as their needs grow. The system doesn't require all-or-nothing adoption.

**Community Extension**: Third-party developers can create custom blueprints without modifying the core system. This enables an ecosystem of specialized generators for different domains or frameworks.

## Project Structure Map

```
NOSP-/
├── packages/
│   └── nosp-core/                    # Core DSL engine
│       ├── src/
│       │   ├── parser/               # DSL parsing (lexer, parser, AST)
│       │   ├── generator/            # Code generators
│       │   │   ├── entity/           # Entity generator
│       │   │   ├── service/          # Service generator
│       │   │   └── api/              # API generator
│       │   ├── blueprint/            # Blueprint system
│       │   │   ├── node/             # Node.js blueprint
│       │   │   └── python/           # Python blueprint (planned)
│       │   ├── compiler/             # DSL compilation
│       │   ├── linker/               # Cross-file reference resolution
│       │   └── validator/            # DSL validation
│       └── tests/
├── examples/
│   ├── todo-app/                     # Todo application example
│   ├── blog-api/                     # Blog API example
│   └── e-commerce/                   # E-commerce example (planned)
├── docs/
│   ├── specification/
│   │   ├── entity-dsl.md             # Entity DSL specification
│   │   ├── service-dsl.md            # Service DSL specification
│   │   └── api-dsl.md                # API DSL specification
│   ├── guides/
│   │   ├── getting-started.md        # Getting started guide
│   │   ├── blueprint-authoring.md    # Blueprint authoring guide
│   │   └── generator-development.md  # Generator development guide
│   └── architecture/
│       ├── overview.md               # Architecture overview
│       └── decisions.md              # Architecture decision records
├── cli/                              # CLI interface
│   ├── src/
│   └── tests/
└── tools/                            # Development tools
    ├── dsl-linter/                   # DSL linting
    ├── blueprint-validator/          # Blueprint validation
    └── code-formatter/               # Generated code formatting
```

## Terminology Glossary

- **DSL**: Domain-Specific Language—the custom specification language used to define application structure
- **Entity**: A data model with typed fields, relationships, and validation rules
- **Service**: Business logic that operates on entities, defining operations and their orchestration
- **API**: External interface that exposes services through a defined protocol (REST, GraphQL, etc.)
- **Blueprint**: A configuration that defines which generators to run and how to combine their outputs
- **Generator**: A module that reads DSL input and produces code output in a target language
- **Field**: A typed property of an entity, with optional constraints and default values
- **Operation**: A discrete unit of work defined in a service, with inputs, outputs, and business rules
- **Endpoint**: A single API route that maps to one or more service operations
- **Annotation**: Metadata attached to DSL elements using the `@` prefix, providing instructions to generators

## Evolution History

### Phase 1: Foundation (Current)
- Entity DSL parser and generator
- Service DSL parser and generator
- API DSL parser and generator
- Node.js blueprint for REST APIs
- CLI with basic generate command

### Phase 2: Maturation (Next)
- Cross-file reference resolution
- Comprehensive validation and error reporting
- Incremental generation (only regenerate changed files)
- Plugin system for custom generators

### Phase 3: Ecosystem (Future)
- Multiple language blueprints (Python, Go, Rust)
- GUI for DSL authoring
- Community blueprint marketplace
- Integration with existing frameworks (NestJS, Express, FastAPI)

## Open Questions and Considerations

### How should we handle breaking changes in the DSL?
The DSL will evolve as the project matures. We need a strategy for managing breaking changes that doesn't invalidate existing specifications. Options include versioned DSL syntax, migration tools, or backward-compatible extensions.

### What level of customization should generators support?
Generators currently produce fixed output. As the project matures, users will want to customize the generated code—adding custom middleware, modifying templates, or injecting additional logic. We need a mechanism for this that doesn't require forking the generators.

### How do we test generated code?
Testing generated code presents a unique challenge: the tests themselves might need to be generated, or we need a way to verify that generated code behaves correctly without maintaining hand-written tests for every possible DSL input.

### What's the right balance between convention and configuration?
The system currently relies heavily on convention—generated code follows predictable patterns. As we add more configuration options, we risk creating a system that's as complex as the code it's trying to replace. We need to identify which decisions should be configurable and which should be fixed conventions.

## Mental Models for Development

### The Specification-Implementation Bridge
Think of the DSL as one side of a bridge and the generated code as the other. The generators are the bridge itself. When working on any part of this system, always consider both sides: how will this DSL change affect the generated code? How will this generator change affect the DSL's expressiveness?

### The Predictability Principle
Every decision in this system should be predictable. Users should be able to look at a DSL file and know exactly what code will be generated. If a generator produces surprising output, either the DSL is unclear or the generator is wrong. There should be no "magic" behavior.

### The Composability Imperative
DSL files, generators, and blueprints should all be composable. A user should be able to combine entity definitions from multiple files, use generators independently, and swap blueprints without changing their specifications. If something isn't composable, it's a design smell.

### The Documentation Requirement
Every public API, every DSL syntax, every generator behavior must be documented. If something isn't documented, it doesn't exist from the user's perspective. Documentation is not an afterthought—it's a core part of the design process.