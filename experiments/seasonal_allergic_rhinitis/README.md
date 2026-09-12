# Seasonal allergic rhinitis RAG experiment

This directory preserves the earlier source-backed allergic-rhinitis experiment
outside the active backend. It is retained as engineering history and as a
possible source for future `CARE-004` work; it is not imported by the current
MediMatch runtime.

## Contents

- `scenario_config/`: source registry and original experiment notes.
- `data/source_documents/`: downloaded and parsed source documents.
- `indexes/`: generated document and medicine candidate indexes.
- `scripts/`: historical preparation and retrieval commands.
- `src/`: the experiment-only document retriever.
- `tests/`: the historical preparation test, renamed so the main backend test
  suite does not collect it.

The downloaded documents and generated indexes remain local and are ignored by
Git. The scripts preserve the implementation snapshot but are not part of the
supported application startup path. Before reactivating the experiment, update
its paths and dependencies against the current RAG Schema and add dedicated
tests.
