# Plan: Help center knowledge base (RAG)

- Spec: specs/04-knowledge-base/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
- Load every `.md` file in `data/help/` with its `#` title and file name (K1).
- Split each page at `##` headings with `MarkdownHeaderTextSplitter` (or plain Markdown parsing), then split long sections with `RecursiveCharacterTextSplitter` from `langchain-text-splitters` (`chunk_size=max_chars`, `chunk_overlap≈100`) so every chunk is at most 800 characters (K2).
- Build/use the **Pinecone** index with the embedding model from `config.get_embeddings()` and the client from `config.get_vector_client()`. Use `langchain-pinecone` or the `pinecone` client directly (never `langchain-community`).
  - `build_index` ensures the index exists (creates it with dimension from `EMBEDDING_DIM`/embedding size and cosine metric if missing), deletes all vectors in the configured namespace, and upserts every chunk with metadata (K3 to K5).
  - Search embeds the query with the **same** `embeddings` object, queries Pinecone for the top 3 with scores in the configured namespace, drops results below `min_score`, and catches every Pinecone error into a clear `error` result (K6 to K8).
- The rebuild command in `copilot/cli.py` calls `build_index` with settings values (`PINECONE_INDEX`, `PINECONE_NAMESPACE`) and prints the pages and chunks numbers.
- Tests never touch Pinecone: `fake_pinecone()` in `tests/fakes.py` is an in-memory stand-in for the client/index/namespace calls. Real Pinecone is used only by the rebuild hand check and eval E1.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/knowledge.py | new | `load_help_pages`, `split_pages`, `build_index`, `HelpSearch` (contract names) |
| copilot/cli.py | changed | `rebuild-index` command (K5) |
| copilot/config.py | changed (setup P3) | `get_embeddings()`, `get_vector_client()`; `python -m copilot.config rag` check |
| tests/fakes.py | changed (setup P4) | `fake_embeddings()`, `fake_pinecone()` helpers |
| tests/test_knowledge.py | new | tests for K1 to K8 |
| tests/test_setup.py | changed (setup P6) | 3 Phase 2 setup tests: 20 help pages + 25 customers, 64-number fake embeddings, fake Pinecone + Pinecone settings |

Setup files (P1 to P7: packages, `.env.example`, `.env`, `.gitignore`, config, fakes, setup tests) belong to the `change/phase-2` pull request and are done before this feature branch. Feature 4 only builds the knowledge base and the rebuild command.

## 3. Data
- Loaded page (LangChain `Document`): `page_content` = full Markdown text; metadata:
  ```json
  {"file": "07-refund-policy.md", "title": "Refund policy"}
  ```
- Chunk (LangChain `Document`): metadata:
  ```json
  {"file": "07-refund-policy.md", "title": "Refund policy", "heading": "How refunds are paid", "source": "Refund policy › How refunds are paid"}
  ```
- Pinecone index: name from `PINECONE_INDEX` (`quickbasket-help`), dimension from `EMBEDDING_DIM`/embedding size (768 in real settings, 64 in tests), metric `cosine`.
- Pinecone record in namespace `quickbasket_help` (or `PINECONE_NAMESPACE`): id (uuid), `values` vector (size `EMBEDDING_DIM`), `metadata` = chunk metadata plus the chunk text (for example `text`).
- Search result:
  ```json
  {"found": true, "results": [{"text": "...", "source": "Refund policy › How refunds are paid", "file": "07-refund-policy.md", "score": 0.87}], "error": null}
  ```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `load_help_pages(folder="data/help")` | folder | list of `Document`s, metadata `file`, `title` | K1 |
| `split_pages(pages, max_chars=800)` | pages, max size | list of chunk `Document`s, metadata `file`, `title`, `heading`, `source` | K2 |
| `build_index(client, embeddings, index="quickbasket-help", namespace="quickbasket_help", folder="data/help")` | Pinecone client, embeddings, index name, namespace, folder | `{"pages": int, "chunks": int}`; ensures the index exists, deletes old vectors in the namespace, upserts all chunks | K3, K4, K5 |
| `HelpSearch(client, embeddings, index="quickbasket-help", namespace="quickbasket_help", min_score=0.6)` | Pinecone client, embeddings, index name, namespace, cutoff | object with `search(query)` | K3, K4, K6, K7 |
| `HelpSearch.search(query)` | text | `{"found": bool, "results": [{"text", "source", "file", "score"}], "error": str or None}` | K6, K7, K8 |
| `get_embeddings()` / `get_vector_client()` (in config.py) | settings | embedding model / Pinecone client (`Pinecone(api_key=PINECONE_API_KEY)`) | K3, K4 |
| CLI `rebuild-index` | settings (`PINECONE_INDEX`, `PINECONE_NAMESPACE`) | prints pages and chunks | K5 |

Internal helpers (allowed, not part of the contract): markdown heading splitter, chunk post-processor that keeps metadata, error wrapper for Pinecone calls, metadata-to-result converter.

## 5. Screens
No screen. The rebuild command prints:
```
Help index rebuilt: 20 pages, N chunks
```
(Exact wording is free; it must show both numbers.)

## 6. Test plan
All tests use `fake_embeddings()` and `fake_pinecone()`; no network and no `.env`.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_K1_help_pages_load_20 | K1-a, K1-e | tests/test_knowledge.py |
| test_K1_page_titles_and_files | K1-b | tests/test_knowledge.py |
| test_K1_non_markdown_ignored | K1-c | tests/test_knowledge.py |
| test_K1_no_policies_md_chunk | K1-d | tests/test_knowledge.py |
| test_K2_chunks_split_at_headings | K2-a, K2-c | tests/test_knowledge.py |
| test_K2_chunk_metadata_and_source | K2-b, K2-g | tests/test_knowledge.py |
| test_K2_800_ok_801_splits | K2-d | tests/test_knowledge.py |
| test_K2_2000_chars_overlap_no_loss | K2-e | tests/test_knowledge.py |
| test_K2_page_without_heading | K2-f | tests/test_knowledge.py |
| test_K3_fake_embeddings_same_and_64 | K3-a, K3-b | tests/test_knowledge.py |
| test_K3_index_vectors_64_and_query_same_model | K3-c, K3-d | tests/test_knowledge.py |
| test_K3_embedding_model_from_settings | K3-e | tests/test_knowledge.py |
| test_K4_vector_client_from_settings | K4-a | tests/test_knowledge.py |
| test_K4_index_and_namespace_used | K4-b, K4-c | tests/test_knowledge.py |
| test_K4_namespaces_stay_separate | K4-d | tests/test_knowledge.py |
| test_K4_index_created_with_dimension_and_cosine | K4-e | tests/test_knowledge.py |
| test_K5_build_index_counts_and_vectors | K5-a | tests/test_knowledge.py |
| test_K5_rebuild_twice_same_numbers_no_duplicates | K5-b | tests/test_knowledge.py |
| test_K5_rebuild_removes_stale_vectors_only_in_namespace | K5-c, K5-d | tests/test_knowledge.py |
| test_K5_rebuild_index_command_prints_counts | K5-e, K5-f | tests/test_knowledge.py |
| test_K6_exact_chunk_text_found_first | K6-a, K6-d | tests/test_knowledge.py |
| test_K6_at_most_3_best_first_with_fields | K6-b, K6-c | tests/test_knowledge.py |
| test_K7_best_exactly_min_score_found | K7-b | tests/test_knowledge.py |
| test_K7_below_min_score_not_found | K7-a, K7-c | tests/test_knowledge.py |
| test_K7_min_score_from_settings | K7-d | tests/test_knowledge.py |
| test_K8_client_error_returns_clear_error | K8-a, K8-c | tests/test_knowledge.py |
| test_K8_missing_index_or_namespace_no_crash | K8-b | tests/test_knowledge.py |

Cutoff tests with exact scores (0.60, 0.599, 0.65, 0.59) use a small stub Pinecone client whose query returns controlled scores, or a stub embeddings whose similarity is known. No real model, no real Pinecone.

## 7. Risks
- **Fake embeddings do not understand meaning.** Searching exact chunk text scores near 1; unrelated text may not score low in a meaningful way. Real question matching is checked only by eval E1 with real embeddings.
- **Splitting at headings plus size** can lose a heading or duplicate text. Tests check chunk metadata, length, overlap and no text loss.
- **`langchain-pinecone` / `pinecone` API versions differ.** Check the installed version and the official docs before writing the code (AGENTS.md section 6).
- **Pinecone index creation is slow or fails** (wrong key, quota, dimension mismatch). The rebuild command reports a clear error; the setup check `copilot.config rag` prints "Pinecone OK". The index dimension must equal `EMBEDDING_DIM`; if the setting changes, create a new index or delete and recreate it in the console.
- **Pinecone down or key missing**: `HelpSearch.search` must catch all exceptions and return `found: false` with `error`; the agent then apologises and offers a ticket (A11).
- **No local vector database**: tests must never call Pinecone. Always pass `fake_pinecone()` (or a stub client) to `build_index`/`HelpSearch` in tests; real Pinecone only in the hand check and E1.
- **Namespace isolation**: only the configured namespace is cleared by rebuild; tests prove another namespace keeps its vectors.
- **Metadata size limits**: keep chunk text and metadata well below Pinecone's metadata size limit (800-character chunks are small). Check the current limit in the Pinecone docs.
- **Cutoff with real embeddings**: with the default `0.6`, the hand-check question "Do you have a shop in Lahore?" scored 0.6787 and was returned. The local `.env` uses `MIN_SCORE=0.7` for the Feature 4 hand checks; confirm the final value with evals E1/E2.
