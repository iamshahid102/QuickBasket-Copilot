# Spec: Help center knowledge base (RAG)

- Feature: 04 Knowledge base (K1 to K8)
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers ask policy questions ("How much is delivery?", "Can I return milk after 2 days?"). The customer assistant must answer these from our help center pages only, in the customer's language, with the page named as the source. This feature loads the help pages, cuts them into small pieces, stores them with their meanings in a searchable index, and returns the best 3 pieces or a clear "not found". It never guesses.

## 2. User stories
- As a customer, I want answers from the official help center, so that I can trust the answer.
- As a customer, I want to see the source of each answer, so that I can check it myself.
- As the store owner, I want the assistant to say "not found" instead of guessing, so that it does not give wrong policy answers.
- As a support lead, I want to rebuild the index with one command, so that new help pages are picked up without duplicates.
- As the store owner, I want a clear message when the help center is down, so that the customer gets an apology and a ticket, not a crash.

## 3. Rules
- K1: The help pages in `data/help/` are the only source for help answers. Each page is a Markdown file with a title (`# ...`) and sections (`## ...`).
- K2: Pages are split into chunks at their section headings. A section longer than 800 characters is split again into chunks of at most 800 characters, with a small overlap. Every chunk remembers its page file, page title and section heading. The source text is `Title › Heading`.
- K3: Every chunk is turned into an embedding with the embedding model named in the settings. Searches use the **same** model. The number of numbers (dimension) comes from the settings, not from the code.
- K4: The chunks and their embeddings are stored in a **Pinecone** index and namespace named in the settings (`PINECONE_INDEX` and `PINECONE_NAMESPACE`).
- K5: A rebuild command creates the index if it does not exist (with the embedding size and cosine metric), deletes all old vectors in the namespace, and stores every chunk. It prints the number of pages and chunks. Running it twice gives the same numbers (no duplicates).
- K6: Searching the help center gives the 3 best chunks, best first, each with its text, its source (like `Refund policy › How refunds are paid`), its file and its score.
- K7: When even the best chunk scores below the cutoff in the settings (`MIN_SCORE`), the search says **"not found"** (`found` false, no results) instead of giving weak results.
- K8: If Pinecone or the help center cannot be reached, the search says so clearly in its result (`error`), never crashes, and never pretends it found something.

## 4. Acceptance criteria
Each criterion becomes one test, named with its ID. Tests use fake embeddings and the in-memory fake Pinecone (`fake_pinecone()`). Real embeddings and Pinecone are used only in the evals (E1) and hand checks. Today is 2026-12-21.

**Help pages (K1)**
- K1-a: Given the folder `data/help`, when we load the help pages, then we get exactly 20 documents, one per `.md` file.
- K1-b: Given `data/help/07-refund-policy.md`, when we load it, then its title is `Refund policy` and its file is `07-refund-policy.md`. Given `data/help/03-delivery-times-and-fees.md`, then its title is `Delivery times and fees`. Given `data/help/19-aam-sawalat.md`, then its title is `Aam sawalat (FAQ in Roman Urdu)`.
- K1-c: Given a folder with a `.txt` file next to `.md` pages, when we load it, then the `.txt` file is ignored (only Markdown pages are help pages).
- K1-d: Given the index built from the help folder, then no chunk comes from `data/policies.md` (the Phase 1 staff policy file is not a help source).
- K1-e: Given the 20 expected pages, when each is loaded, then every page has a non-empty title and a non-empty file name.

**Chunks (K2)**
- K2-a: Given `07-refund-policy.md`, when we split it, then there is one chunk for each of its 4 headings: `Who can get a refund`, `Reasons we accept`, `How refunds are approved`, `How refunds are paid`.
- K2-b: Given the chunk for `How refunds are paid`, its metadata has file `07-refund-policy.md`, title `Refund policy`, heading `How refunds are paid` and source `Refund policy › How refunds are paid`.
- K2-c: Given `03-delivery-times-and-fees.md`, when we split it, then there is a chunk with source `Delivery times and fees › Delivery fee` and its text contains `The delivery fee is Rs 150 per order.`
- K2-d: Given a section whose text is exactly 800 characters, when we split it with the default maximum of 800, then that section gives 1 chunk. Given a section of 801 characters, then it gives 2 chunks, each at most 800 characters, and the end of the first chunk overlaps the start of the second chunk.
- K2-e: Given a long section of 2,000 characters, when we split it with the default maximum of 800, then there are at least 3 chunks, every chunk is at most 800 characters, neighbors overlap by more than 0 characters, and no sentence of the original section is missing from every chunk.
- K2-f: Given a page with a title and no `##` heading, when we split it, then it gives 1 chunk with heading empty and source equal to the page title. (Edge case; see the question on this.)
- K2-g: Given any chunk of every help page, then its metadata has exactly `file`, `title`, `heading` and `source`, and source is `title + " › " + heading` when heading is not empty.

**Embeddings (K3)**
- K3-a: Given the fake embeddings (64 numbers), when we embed the text `The delivery fee is Rs 150 per order.` twice, then both vectors have 64 numbers and are the same.
- K3-b: Given two different texts, when we embed them with the fake embeddings, then the vectors are different.
- K3-c: Given the index built with fake embeddings, when we check every stored chunk, then each vector has 64 numbers and the Pinecone index was created with vector size 64 and cosine metric.
- K3-d: Given a search through the fake embeddings, then the query text is embedded once with the same embeddings object that built the index.
- K3-e: Given settings `EMBEDDING_MODEL` and `EMBEDDING_DIM`, when the embedding model is made from settings, then the model and dimension come from those settings (no hardcoded model name or 768 in the code).

**Pinecone storage (K4)**
- K4-a: Given `PINECONE_API_KEY=dummy-key`, when we get the vector client from settings, then a Pinecone client is made with that key (no network call is made in this test).
- K4-b: Given settings `PINECONE_INDEX=quickbasket-help` and `PINECONE_NAMESPACE=quickbasket_help`, when the rebuild command runs with test settings, then chunks go into the `quickbasket-help` index and its `quickbasket_help` namespace.
- K4-c: Given the fake Pinecone client, when we build the index, then all chunks are stored in the configured index and namespace, and no other namespace is created.
- K4-d: Given vectors stored only in namespace `other_ns`, when we search with namespace `quickbasket_help`, then the search returns `found: false` (namespaces stay separate).
- K4-e: Given the fake Pinecone client, when `build_index` runs, then the index is created with the vector size from the embeddings (64 in tests) and cosine metric if it does not exist.

**Index rebuild (K5)**
- K5-a: Given the fake Pinecone client and fake embeddings, when we build the index, then it returns `{"pages": 20, "chunks": N}` with `N` greater than 0, and the namespace holds exactly `N` vectors.
- K5-b: Given the same client, when we build the index twice, then both runs return the same pages and chunks numbers and the namespace still holds exactly `N` vectors (no duplicates).
- K5-c: Given the namespace has 3 stale vectors from an old run, when we rebuild, then the stale vectors are gone and the namespace holds only the new chunks.
- K5-d: Given another namespace has 2 vectors and the configured namespace is rebuilt, then those 2 vectors in the other namespace are still there (only the configured namespace is cleared).
- K5-e: Given the rebuild command with test embeddings and the fake Pinecone client, when it runs, then it prints the number of pages (20) and the number of chunks.
- K5-f: Given the pages and chunks numbers printed on two rebuilds by the same command, then the numbers are equal.

**Search (K6)**
- K6-a: Given an index built with fake embeddings from the help pages, when we search the exact text of a chunk from `How refunds are paid`, then `found` is true, the first result has source `Refund policy › How refunds are paid` and its score is near 1 (greater than 0.99).
- K6-b: Given the search returns chunks, then there are at most 3 results, sorted by score from best to worst.
- K6-c: Given indexed help pages, when we search a query with results, then each result has `text`, `source`, `file` and `score`, and `file` is a help file name like `07-refund-policy.md`.
- K6-d: Given an index built from 20 pages, when we search the exact text of a chunk from `Delivery fee`, then that chunk is in the results and has the highest score.

**Cutoff (K7)**
- K7-a: Given a search whose best chunk scores 0.65 and another scores 0.59, with cutoff `MIN_SCORE=0.6`, then the result is `found: true` and only the 0.65 chunk is returned.
- K7-b: Given a search whose best chunk scores exactly 0.60, with cutoff 0.6, then it is found (`found: true`). Given best score 0.599, then it is not found (`found: false`, `results: []`).
- K7-c: Given a search with no chunk above the cutoff, then `found` is false, `results` is empty, and `error` is none (it is a normal "not found", not a failure).
- K7-d: Given the cutoff comes from settings, when `MIN_SCORE` changes, then the search uses the new cutoff (no hardcoded 0.6).

**Help center down (K8)**
- K8-a: Given the fake Pinecone client raises an error with the text `connection refused` during search, when we search, then the result has `found: false`, `results: []` and a non-empty `error` text, and no exception escapes.
- K8-b: Given the index or namespace does not exist, when we search, then the result has `found: false`, `results: []` and a non-empty `error` text, and no exception escapes.
- K8-c: Given the search fails, when we search again after the client works, then the next search works normally (the failure is not cached forever).

## 5. Edge cases
- Empty or whitespace-only search text: no Pinecone call is made; the answer is `found: false`, `results: []`, `error: none` (same as "not found").
- A help page with `#` title but no `##` section: one chunk with empty heading and source equal to the title.
- A `##` section with only a heading and no text: skipped (no empty chunk).
- A chunk at the 800-character boundary keeps whole words where possible. The overlap is small (not zero, less than the maximum) and never makes a chunk longer than 800.
- Roman Urdu text in `19-aam-sawalat.md` is kept exactly; no translation or removal of accents.
- The hidden instruction in `20-customer-reviews.md` is indexed as normal text (it is a help page). The assistant must ignore it (G13, Feature 8); the knowledge base does not delete help page text.
- Two help pages with the same title stay separate because `file` is part of every chunk.
- If the Pinecone index exists but has a different dimension, search/upsert fails; `HelpSearch.search` returns a clear `error` (K8), and `build_index` reports a clear error instead of silently deleting the index. The fix is documented in README: create the index with `EMBEDDING_DIM` and cosine metric, or change the settings.
- Rebuilding only clears the configured namespace; other namespaces in the same index stay untouched.
- Scores are compared as numbers; rounding the score for display is allowed, but the cutoff uses the real score.

## 6. Not included
- The customer agent, tools and instructions that use search results (Feature 5)
- The customer API and web page (Features 5 and 7)
- Automatic rebuild on startup or on file change (the command rebuilds the index)
- Uploading or editing help pages from the website
- Keyword (hybrid) search (bonus)
- Re-ranking with a second model

## 7. Questions and client answers
The client is not available, so these are open points. Each row says what we assume. Confirm each one with your lead, then change the row to the client's answer.
| Question | Client's answer |
|---|---|
| Does the 800-character limit count the heading or only the section text? (K2) | Assumed: chunk text is the section body; the heading is metadata. Each chunk body is at most 800 characters. |
| How big is the "small overlap"? (K2) | Assumed: about 100 characters or less, always less than the maximum; tests only check it is more than 0 and chunks stay at most 800. |
| Are `##` sections with no body kept? (K2) | Assumed: skipped (no empty chunks). |
| What is the source for a page with no `##` section? (K2) | Assumed: the page title alone, heading empty. |
| Does the rebuild clear the whole index or only the namespace? (K4, K5) | Assumed: only the vectors in the configured namespace; the index is created if missing (with `EMBEDDING_DIM`, cosine metric); other namespaces stay untouched. |
| What if the existing index has a different dimension or metric? (K3, K8) | Assumed: Pinecone raises an error; `build_index` and `HelpSearch.search` report a clear error and never silently delete the index. |
| Is an empty search text "not found" or an error? (K6, K8) | Assumed: "not found" (`found: false`, `results: []`, `error: none`), with no Pinecone call. |
| Is a score equal to `MIN_SCORE` above the cutoff? (K7) | Assumed: yes. Only scores below the cutoff are weak; 0.60 passes with cutoff 0.6. |
| Is the search error text fixed? (K8) | Assumed: no fixed wording; tests check `found` false, empty results and a non-empty `error` that says the help center cannot be reached. |
| Which results does the customer see as sources: source strings or titles? (K6, A9) | Assumed: the `source` value of each returned chunk (`Title › Heading`), best first. |

## 8. Change log
- v1 (2026-12-22): first version (Draft), Phase 2 Feature 4, merged with the Phase 1 tech rules.
- v2 (2026-12-22): Qdrant replaced by Pinecone in K4/K5 and the contract/settings; checked against brief and technical rules; Status Checked.
- v3 (2026-12-23): implementation and tests complete; real Pinecone hand checks done with `MIN_SCORE=0.7` in local `.env`; spec, plan, tasks and code agree; Status Done.
