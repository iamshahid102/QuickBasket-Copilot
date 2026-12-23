# Tasks: Help center knowledge base (RAG)

- Plan: specs/04-knowledge-base/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (K1, K2): Write failing tests for loading help pages and splitting chunks | Files: tests/test_knowledge.py | Done when: every K1/K2 criterion has a test named with its ID, the tests run and fail, and the work is committed as "Tests: knowledge base pages and chunks (failing)"
- [x] 2 (K3, K4, K5): Write failing tests for embeddings, Pinecone settings/index/namespace and index rebuild | Files: tests/test_knowledge.py | Done when: every K3/K4/K5 criterion has a test, the tests run and fail, and the work is committed
- [x] 3 (K6, K7, K8): Write failing tests for search, cutoff and errors | Files: tests/test_knowledge.py | Done when: every K6/K7/K8 criterion has a test (including exact 0.60 and 0.599 cutoff and a raising client), the tests run and fail, and the work is committed
- [x] 4 (K1, K2): Build `load_help_pages` and `split_pages` | Files: copilot/knowledge.py | Done when: the K1 and K2 tests pass; 800 and 801 character cases pass; each chunk has file, title, heading and source
- [x] 5 (K3, K4, K5): Build `build_index` | Files: copilot/knowledge.py | Done when: the K3, K4 and K5 tests pass; rebuilding twice gives the same pages and chunks numbers and no duplicates; stale points are removed
- [x] 6 (K6, K7, K8): Build `HelpSearch` with the cutoff and error handling | Files: copilot/knowledge.py | Done when: the K6, K7 and K8 tests pass; `found` is false below the cutoff; Pinecone errors return a clear `error` and never raise
- [x] 7 (K5): Add the `rebuild-index` command | Files: copilot/cli.py | Done when: the K5-e and K5-f tests pass; `uv run python -m copilot.cli rebuild-index` prints pages and chunks with real settings (manually checked with your real key/Pinecone)
- [x] 8 (K1 to K8): Hand checks and final checks | Files: specs/04-knowledge-base/spec.md | Done when: all "Try it" steps of Feature 4 in the assignment work by hand with real embeddings and Pinecone: rebuild twice gives the same numbers, searching "How much is delivery?" puts `03-delivery-times-and-fees.md` first with source and score, searching "doodh kharab tha, wapas kar sakte hain?" returns a fresh-items refund page, and "Do you have a shop in Lahore?" gives not found; `uv run pytest` is all green (Phase 1 tests too); spec Status is Done; spec, plan, tasks and code agree
