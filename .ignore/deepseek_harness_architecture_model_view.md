# DeepSeek Harness: Architecture, Model & View Specification
> Abstracted architectural synthesis derived from the DeepSeek Harness (`deepseek-harness-private`) core documentation, Cordis engine specifications, model adapters, and client view presentation subsystems.

---

## 1. Executive Summary & Design Philosophy

DeepSeek Harness (`dsh`) is an extensible agentic execution platform designed around an uncompromising principle: **Everything is a Plugin**. Built upon the [Cordis](https://github.com/cordiverse/cordis) microkernel framework (originating from *A Programming Paradigm for Spatiotemporal Composability*), there is no privileged, hardcoded core:
- Every capability—the LLM adapter, tool execution pipeline, session persistence, authorization guardrails, and the reactive UI—operates as a Cordis plugin.
- Plugins register services, subscribe to typed lifecycle events, and attach **reversible effects**. When a plugin is unmounted or updated via Hot Module Replacement (HMR), all its registered capabilities, UI slots, and event listeners cleanly unwind without memory leaks or state contamination.

```mermaid
flowchart TB
    subgraph Boot["Layered Boot & Composition Engine"]
        Profile["Named Profile (web / headless)"]
        BaseBundle["dsh-base (LLM, Persistence, Policy, Tools)"]
        AppBundle["dsh-web-app (Web Server, Client UI, Vite)"]
        UserPatch["cordis.patch.yml (User Overrides)"]

        Profile --> BaseBundle --> AppBundle --> UserPatch
    end

    subgraph Kernel["Cordis Microkernel Context (ctx)"]
        Registry["Service & Capability Registry"]
        EventBus["Typed Event Bus (agent/*, session/*, tool/*)"]
        EffectStack["Reversible Effect Stack"]
    end

    subgraph Triad["Architecture - Model - View Triad"]
        Arch["Architecture: Capability Seams & Services"]
        Model["Model Layer: LLM Adapters & Routing"]
        View["View Layer: Session Projection & Reactive UI"]
    end

    Boot --> Kernel
    Kernel --> Triad
```

---

## 2. Core Architecture: Cordis Microkernel & Capability Seams

### 2.1. Layered Composition: Profiles, Bundles & Patches
A running instance of `dsh` is instantiated as a hierarchical plugin tree resolved at boot:
1. **Profiles:** High-level runtime deployment targets (e.g. `web` for full interactive browser UI, `headless` for automated non-interactive batch runners).
2. **Bundles:** Package distribution units packaging configuration rows and service definitions. `dsh-base` provides foundational models, tools, and telemetry; `dsh-web-app` bundles the HTTP server and client assets.
3. **Patches (`cordis.patch.yml`):** Granular declarative overlays capable of targeting any service row by ID, replacing configuration, or inserting specialized out-of-tree plugins.

### 2.2. Service Spine & Capability Seams
Services attach directly to the shared Cordis context (`ctx`). Strict architectural seams isolate interfaces from concrete providers:

| Service Property | Subsystem | Responsibility |
|---|---|---|
| `ctx.agent` | `core/agent` | Agent turn scheduler, status dispatch, and active agent registry |
| `ctx.llm` | `core/llm` | Swappable multi-provider language model inference adapter |
| `ctx.sessions` | `core/session` | Append-only `SessionEvent` durable event log and in-memory store |
| `ctx.systemPrompt`| `core/system-prompt` | Context assembly, dynamic prompt-section injection, and tool schema compilation |
| `ctx.tools` | `core/tools` | Scoped tool registry, permission policy validation, and execution pipeline |
| `ctx.tokenMeter` | `core/token-meter` | Real-time token consumption tracking, cost accounting, and budgeting |
| `ctx.storage` | `core/storage` | Key-value and blob persistence backend |
| `ctx.credentials`| `core/credentials`| Secure write-only credential storage with runtime token redaction |
| `ctx.approval` | `core/approval` | Human-in-the-loop permission prompts and capability gatekeeping |

---

## 3. Model Layer: LLM Adapters, Context Routing & Streaming

The Model layer abstracts disparate artificial intelligence providers into a uniform, reactive streaming interface:

```mermaid
flowchart LR
    UserPrompt["User Prompt / Turn Trigger"] --> Assembler["System Prompt Assembler\n(ctx.systemPrompt)"]
    Assembler --> Compact["Context Compaction & Spillover"]
    Compact --> Adapter["Swappable LLM Adapter\n(ctx.llm)"]

    subgraph Providers["Supported Providers"]
        DS["DeepSeek API\n(deepseek-chat / deepseek-reasoner)"]
        OAI["OpenAI\n(GPT-4o, o1, o3)"]
        Anth["Anthropic\n(Claude 3.5 Sonnet)"]
        Local["Local / Self-Hosted\n(Ollama, vLLM, SGLang)"]
        Cloud["Cloud Gateways\n(AWS Bedrock, GCP Vertex, Azure)"]
    end

    Adapter --> Providers
    Providers --> Stream["Streaming Token Parser\n(agent/stream & agent/reasoning)"]
    Stream --> Dispatch["Tool Call Dispatcher / UI Streamer"]
```

### 3.1. Unified LLM Adapter Protocol (`LLMAdapter`)
- Standardized request envelope normalizes message history, system instructions, tool definitions, temperature, and token budgets.
- Supports native reasoning tokens: streams thoughts (`agent/reasoning`) independently from conversational prose (`agent/stream`), preserving chain-of-thought visibility.

### 3.2. Provider Ecosystem & Security
- **DeepSeek Native:** Direct integration with DeepSeek-V3 and DeepSeek-R1 reasoning models.
- **Enterprise Gateways:** Configurable endpoints supporting standard OpenAI-compatible and Anthropic protocol dialects.
- **Zero-Secret Leakage:** API credentials are write-only. Settings pages and network responses handle redacted cryptographic hashes (`$DSH_HOME/.credentials.yaml`), never exposing raw API keys to client runtime environments.

### 3.3. Context Window Management & Compaction
- **Token Metering:** `ctx.tokenMeter` continuously profiles token consumption per turn.
- **Compaction Policy:** When conversations approach model context thresholds, the compaction engine summarizes older conversation turns or spills large tool results to disk while retaining critical architectural invariants.

---

## 4. View Layer: Session Projection & Reactive UI Architecture

The presentation layer utilizes a modern, reactive Model-View separation powered by decoupled client modules:

```mermaid
flowchart TB
    subgraph Server["Server Core (Cordis Runtime)"]
        EventLog["SessionEvent Store\n(Durable Append-Only Log)"]
        Broadcaster["Event Broadcaster\n(SSE / WebSocket Gateway)"]
        EventLog --> Broadcaster
    end

    subgraph ClientModel["Client Model / Store"]
        StreamConsumer["Event Stream Consumer"]
        SessionStore["Reactive Client Session Store"]
        Broadcaster -->|Live Events| StreamConsumer
        StreamConsumer --> SessionStore
    end

    subgraph ViewLayer["Client View (Conversation Node Assembly)"]
        Timeline["Conversation Timeline"]

        subgraph Nodes["Specialized Visual Node Components"]
            UserNode["User Prompt Card"]
            ThinkNode["Reasoning / Thought Accordion"]
            MarkdownNode["Rich Markdown & Syntax Highlighter"]
            ToolNode["Tool Call & Output Presentation"]
            DiffNode["Interactive Code Diff Viewer"]
            ArtifactNode["Artifact / Canvas Card"]
            MCQNode["Interactive MCQ Clarification Prompt"]
        end

        SessionStore --> Timeline
        Timeline --> Nodes
    end
```

### 4.1. Separation of Durable Replay vs. Transient Telemetry
A foundational architectural invariant divides execution telemetry into two distinct streams:
1. **Durable Replay Stream (`session/event`):** Immutable facts committed to persistence (User inputs, Assistant messages, Tool calls, Tool outputs, Final errors). Allows bit-exact replay and session recovery.
2. **Transient Status Stream (`agent/*`):** Non-persisted real-time telemetry (token deltas, thinking state, cursor positions, agent progress heartbeats). Provides ultra-smooth UI feedback without inflating database storage.

### 4.2. Conversation Node Assembly
The client renders the conversation as an ordered sequence of typed nodes:
- **Thinking / CoT Accordion:** Collapsible disclosure of model reasoning steps with elapsed execution timers.
- **Tool Presentation Slots:** Specialized visual wrappers for individual tools (e.g. bash terminals, file edits with syntax diffs, directory trees).
- **Interactive Action Composers:** Inline interactive elements, such as multiple-choice clarification dialogs (MCQs) and confirmation buttons, pausing the agent until human resolution is submitted.
- **Progressive Disclosure:** Complex state (e.g. raw JSON outputs, execution logs) is collapsed by default, keeping the primary conversation view clean and legible.

---

## 5. Architectural Invariants & Lifecycle Execution

### 5.1. The Turn & Step Execution Sequence
Every user interaction executes across a deterministic state machine:

```
[User Input]
     │
     ▼
(agent/start Turn) ──► Assemble System Prompt & Tools (ctx.systemPrompt)
     │
     ▼
Stream Model Request (ctx.llm)
     │
     ├─► Emit Tokens: "agent/reasoning" (Chain of Thought)
     ├─► Emit Tokens: "agent/stream" (Response Text)
     │
     ▼
Parse Tool Calls
     │
     ├── If None: Commit Assistant Message to Session Log ──► (agent/finish Turn)
     │
     └── If Tool Calls Detected:
             │
             ├── Validate Authorization & Approval (ctx.approval)
             ├── Execute Tool Pipeline (ctx.tools)
             ├── Record Tool Result to Session Log (session/event)
             └── Loop Back: Dispatch next LLM Step with Tool Output
```

### 5.2. Reversible Extensibility Rules
1. **Never mutate external package states directly:** Always declare changes as plugins or configuration patches.
2. **Deterministic Cleanup:** Every service registration, DOM slot attachment, and event listener must register an undo callback with the Cordis lifecycle.
3. **Decoupled Contracts:** Subsystems communicate exclusively through typed interfaces (`ctx.*`) and documented events, preventing circular package coupling.
