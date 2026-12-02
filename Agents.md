# AGENTS.md

# Company AI Assistant — Project Guidelines

## 1. Project Overview

We are building a Company AI Assistant that helps users interact with company knowledge, retrieve information, and perform tasks through AI agents.

The application follows a **Modular Monolith Architecture with Hexagonal Architecture principles**.

The backend is developed using Python and FastAPI. We use LangGraph for agent orchestration where appropriate, PostgreSQL with pgvector for knowledge storage and vector retrieval, and MCP integrations for external services.

### Main Project Objectives

- Answer company-related questions using internal knowledge.
- Answer course eligibility and admission-related questions.
- Help enrolled students with academic information.
- Perform useful operations through tools and external APIs.
- Integrate external services through MCP.
- Coordinate specialist agents through a Supervisor Agent.

---

## 2. Project Agents

The application contains five main agents.

### 2.1 Course Eligibility RAG Agent

**Responsibility:** Answer questions from prospective students about course eligibility and admission requirements.

Example questions:
- What are the eligibility criteria for BCA?
- Can a diploma holder apply for this course?
- What is the minimum percentage required?
- Which qualifications are accepted for admission?

Rules:
- Retrieve information only from the eligibility knowledge category.
- Use the shared knowledge retrieval infrastructure.
- Follow an admission-focused system prompt.
- Do not invent admission criteria.
- Include document sources and page references when available.
- Clearly communicate when information is unavailable.

### 2.2 Academic Knowledge RAG Agent

**Responsibility:** Answer questions from enrolled students about academic information.

Example questions:
- What is the attendance policy?
- Explain the examination guidelines.
- What topics are covered in the syllabus?
- What are the assignment submission rules?

Rules:
- Retrieve information only from the academic knowledge category.
- Use the shared knowledge retrieval infrastructure.
- Follow an academic-focused system prompt.
- Do not invent academic policies.
- Include document sources and page references when available.
- Clearly communicate when information is unavailable.

### 2.3 Tools Agent

**Responsibility:** Perform operations using available tools and APIs.

Examples:
- Google Maps operations.
- Calculations.
- External API requests.
- Other utility operations.

Rules:
- Use only registered and approved tools.
- Validate tool inputs.
- Handle API failures and timeouts.
- Never expose API keys or secrets.
- Request confirmation for sensitive or irreversible actions when required.

### 2.4 MCP Agent

**Responsibility:** Interact with external applications through Model Context Protocol (MCP).

Initial integrations may include:
- Google Calendar
- Google Drive
- Google Sheets

Rules:
- MCP is an integration protocol, not a separate database or an independent external service by itself.
- Use the configured MCP client and connection-management infrastructure.
- Keep credentials and OAuth tokens server-side.
- Respect user permissions and granted OAuth scopes.
- Handle connection failures and tool errors.
- Require confirmation before sensitive write operations.

### 2.5 Supervisor Agent

**Responsibility:** Coordinate specialist agents and determine which agent or agents should handle a user request.

Examples:
- Eligibility question → Course Eligibility Agent.
- Attendance policy question → Academic Agent.
- Google Maps request → Tools Agent.
- Google Calendar request → MCP Agent.
- A request requiring multiple knowledge areas → Delegate to relevant agents and combine their results.

Rules:
- Do not implement all specialist functionality inside the Supervisor.
- Delegate work to the appropriate agents.
- Support multiple-agent execution when necessary.
- Combine specialist responses into a clear final answer.
- Handle agent failures and partial results.
- Never expose internal reasoning or private tool outputs to users.
- Follow the common agent input/output contracts.

---

## 3. Architecture Guidelines

### 3.1 Modular Monolith

We use a single backend application with logically separated modules.

Do not introduce microservices unless there is a clear architectural requirement and approval.

Each module should have a clearly defined responsibility.


### 3.3 Shared Infrastructure

The following infrastructure should be shared wherever possible:

- Database connection and session management.
- LLM provider initialization.
- LLM fallback and retry mechanisms.
- Embedding generation.
- Document ingestion.
- Chunking.
- Vector retrieval.
- MCP connection management.
- Logging and exception handling.
- Authentication and authorization.

Avoid duplicating these implementations inside individual agents.

---

## 4. Mandatory Coding Rules

### 4.1 SOLID Principles

All code must follow SOLID principles.

**S — Single Responsibility Principle**

Every class and module should have one clear responsibility.

Example:
- Document ingestion handles ingestion.
- Embedding service handles embedding generation.
- Retriever handles retrieval.
- Agent handles its own reasoning and business rules.

**O — Open/Closed Principle**

Components should be extendable without repeatedly modifying existing working implementations.

Example: Adding another LLM provider should not require rewriting every agent.

**L — Liskov Substitution Principle**

Implementations of the same interface must be interchangeable without breaking expected behavior.

**I — Interface Segregation Principle**

Prefer small, focused interfaces over large interfaces that force components to implement unnecessary methods.

**D — Dependency Inversion Principle**

High-level business logic should depend on abstractions, not concrete infrastructure implementations.

### 4.2 Follow Existing Infrastructure Code

**The `infra/` folder is the reference implementation for shared infrastructure.**

Before implementing any new functionality:

1. Inspect the existing `infra/` folder.
2. Understand the existing implementation.
3. Reuse existing utilities, providers, database sessions, and abstractions.
4. Follow the existing naming conventions and coding patterns.
5. Extend existing implementations when appropriate.

Do not:
- Create another database engine or session manager.
- Initialize separate LLM provider instances unnecessarily.
- Create duplicate retry or fallback implementations.
- Implement another embedding client when one already exists.
- Bypass existing infrastructure abstractions.
- Introduce another dependency for functionality already available in the project.

If a required implementation is missing, discuss and agree on its location before introducing it.

### 4.3 General Python Standards

- Use Python type hints.
- Prefer Pydantic models for data validation and structured contracts.
- Use asynchronous functions for I/O operations where appropriate.
- Use meaningful variable, function, class, and module names.
- Avoid unnecessarily large functions and classes.
- Avoid global mutable state.
- Use dependency injection where appropriate.
- Handle exceptions explicitly.
- Never use bare `except:` statements.
- Do not silently swallow exceptions.
- Avoid unnecessary code duplication.
- Write comments to explain why something is done, not merely repeat the code.
- Use logger for debugging

---

## 5. Database Guidelines

We use:

- PostgreSQL
- SQLAlchemy 2.x
- Async database sessions
- Alembic for migrations
- pgvector for vector storage

### 5.1 Database Rules

- Reuse the database configuration and session management from `infra/`.
- Use the existing SQLAlchemy `Base`.
- Keep database models separate from API schemas.
- Use UUID primary keys where appropriate.
- Define foreign keys and constraints correctly.
- Use relationships where necessary.
- Avoid raw SQL when the existing SQLAlchemy implementation is sufficient.
- Never create a database connection inside an agent.
- Use the injected async session.
- Never share one `AsyncSession` between concurrent tasks.

### 5.2 Knowledge Database Design

We maintain two primary knowledge tables.

#### Sources Table

Stores uploaded document information.

Important fields include:

- `id`
- `filename`
- `file_hash`
- `file_size`
- `mime_type`
- `storage_key`
- `knowledge_type`
- `uploaded_at`
- `ingested_at`
- `updated_at`
- `ingestion_status`
- `ingestion_error`
- `chunk_count`
- `chunking_version`
- `chunking_config`
- `embedding_config`

Supported knowledge categories:

- `eligibility`
- `academic`

Supported ingestion statuses:

- `pending`
- `processing`
- `partial`
- `completed`
- `failed`

#### Chunks Table

Stores extracted document chunks, table data, and vector embeddings.

Important fields include:

- `id`
- `source_id`
- `filename`
- `chunk_index`
- `page_number`
- `text`
- `content_type`
- `structured_content`
- `token_count`
- `chunk_metadata`
- `embedding_status`
- `embedding`

Supported content types:

- `text`
- `table`

Table extraction should preserve structured table information in `structured_content` using JSONB, while keeping a readable textual representation in `text` for embedding and retrieval.

### 5.3 Knowledge Retrieval Rules

- Both RAG agents share the same database and retrieval infrastructure.
- Eligibility retrieval must filter by `knowledge_type = 'eligibility'`.
- Academic retrieval must filter by `knowledge_type = 'academic'`.
- Normal retrieval must only use sources with `ingestion_status = 'completed'`.
- Only chunks with `embedding_status = 'completed'` and a valid embedding should participate in vector search.
- Never mix eligibility and academic knowledge accidentally.
- Enforce document access permissions at the retrieval layer, not only through prompts.

### 5.4 Migrations

- Use Alembic for every database schema change.
- Never manually modify production database tables.
- Do not generate conflicting migrations independently.
- Coordinate migration creation and review with the project owner.
- Do not run migrations on every application startup.

---

## 6. RAG and Document Ingestion Guidelines

The shared ingestion pipeline should follow:

1. File upload.
2. File validation.
3. Duplicate detection.
4. Document parsing.
5. Text and table extraction.
6. Chunking.
7. Embedding generation.
8. Database storage.
9. Ingestion status update.

### Partial Ingestion and Retry

- Preserve successfully generated embeddings when an API rate limit occurs.
- Do not unnecessarily reprocess already completed chunks.
- Track embedding status at chunk level.
- Retry failed embedding operations using bounded retry and backoff.
- Mark a source as `completed` only when all expected chunks have valid embeddings.
- Preserve error information for failed operations.

Do not make incomplete documents available to normal RAG retrieval.

### Table Extraction

- Support extraction of tables from PDFs.
- Store table content in the existing chunks table.
- Preserve table headers and rows in structured JSON.
- Generate readable text from table data for embedding.
- Large tables may be split into smaller chunks while preserving their column headers.

---

## 7. LLM Provider Guidelines

- Use the shared LLM infrastructure in `infra/`.
- Agents must not directly initialize provider SDKs.
- Use the configured factory or provider abstraction.
- Follow the existing retry and fallback mechanisms.
- Retry only appropriate transient errors.
- Do not retry authentication or invalid-request errors unnecessarily.
- Keep model names and provider configurations centralized.
- Never hardcode API keys or secrets.
- Avoid provider-specific logic inside business modules.

---

## 8. API and Streaming Guidelines

We use FastAPI for backend APIs.

- Keep route handlers lightweight.
- Move business logic into application services.
- Use Pydantic request and response schemas.
- Use dependency injection for database sessions and other dependencies.
- Follow existing API response conventions.

### Server-Sent Events (SSE)

The chat API may stream events such as:

- `agent_status`
- `token`
- `source`
- `complete`
- `error`

Rules:

- Do not expose internal reasoning or chain-of-thought.
- Do not expose API keys, access tokens, or sensitive tool information.
- Stream source metadata in a structured format.
- Handle client disconnections.
- Handle streaming errors properly.
- Do not silently switch LLM providers after partial output has already been sent.

---

## 9. Security Guidelines

- Never commit `.env` files or secrets.
- Use environment variables for configuration.
- Keep OAuth tokens and API keys on the backend.
- Validate all external inputs.
- Enforce authentication and authorization.
- Follow least-privilege access.
- Never expose production credentials to student developers.
- Do not log passwords, access tokens, API keys, or sensitive personal data.
- Require confirmation for sensitive external write operations.

---

## 10. Testing Guidelines

Write tests for new functionality.

Use:

- Unit tests for individual services and components.
- Integration tests for database and infrastructure interactions.
- Agent tests for routing and expected behavior.
- Retrieval tests for knowledge-category isolation.
- Evaluation tests for answer accuracy and source grounding.

Important test cases include:

- Eligibility queries must not retrieve academic-only documents.
- Academic queries must not retrieve eligibility-only documents.
- Failed embeddings must not enter normal vector retrieval.
- Partial ingestion must be resumable.
- Agent failures must be handled by the Supervisor.
- Tool and MCP failures must not crash the entire application.

Do not depend on real external API calls in ordinary unit tests. Mock external providers where appropriate.

---

## 11. Git and Team Collaboration

We use a shared GitHub repository.

Branches:

- `main` — production-ready code.
- `dev` — shared development and integration branch.
- `feature/*` — individual development branches.

Rules:

- Never directly push to `main`.
- Do not directly push to `dev` unless explicitly authorized.
- Create feature branches from the latest `dev`.
- Open Pull Requests against `dev`.
- Explain what changed in every Pull Request.
- Resolve review comments before merging.
- Do not commit generated files, virtual environments, secrets, or unnecessary artifacts.
- Pull the latest `dev` changes before starting new work.

Use meaningful branch names:

```text
feature/eligibility-agent
feature/academic-agent
feature/tools-agent
feature/mcp-agent
feature/supervisor-agent
```

---

## 12. Pull Request Guidelines

Every Pull Request should include:

- What was implemented?
- Why was the change needed?
- Which modules were modified?
- Any database migrations added?
- Any environment variables introduced?
- Tests performed.
- Known limitations.

Before submitting a PR:

1. Run the relevant tests.
2. Check formatting and linting.
3. Verify imports.
4. Check for hardcoded credentials.
5. Verify that existing infrastructure is reused.
6. Ensure no unrelated files are modified.

---

## 13. Development Workflow

Before starting a feature:

1. Read this `AGENTS.md`.
2. Inspect the existing project structure.
3. Read relevant files in `infra/`.
4. Understand existing interfaces and contracts.
5. Confirm the feature's responsibility.
6. Identify dependencies on other modules.
7. Implement the feature within its assigned module.
8. Write tests.
9. Submit a Pull Request.

If an architectural decision is unclear, ask the project owner before introducing a new abstraction, dependency, database table, or infrastructure implementation.

---

## 14. Important Project Principles

Always prioritize:

1. Simplicity over unnecessary complexity.
2. Reusability over duplicated implementations.
3. Clear module boundaries.
4. SOLID principles.
5. Type safety and validation.
6. Security and access control.
7. Testability.
8. Consistent code conventions.
9. Shared infrastructure.
10. Maintainability and future extensibility.

**Final Rule:**

Do not rewrite existing working infrastructure just to implement a feature differently. Understand the current implementation first, reuse it wherever possible, and introduce changes only when there is a clear technical reason.

The goal is to build a maintainable, modular, production-minded Company AI Assistant—not an unnecessarily complicated architecture.