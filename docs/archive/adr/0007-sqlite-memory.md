# Decision 7: SQLite for the memory database

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead

## Context
Memory data is small (thousands of rows), local and single-user. Forget must delete everything atomically.

## Decision
Use SQLite (WAL mode, foreign keys on, `ON DELETE CASCADE`) through a small repository module. Embeddings are stored as float32 blobs and loaded into in-memory galleries at start-up.

## Consequences
- No server to run; one file; atomic transactions for forget.
- Single writer: writes are batched by the events module.
- Nearest-neighbour search runs in NumPy on in-memory galleries (fast enough for hundreds of entities).

## Alternatives considered
- **PostgreSQL + pgvector:** powerful, unnecessary operational overhead.
- **JSON files:** no transactions, risky deletes.
