# Third-Party Libraries and Models

MemoryMesh core engine code is written from scratch. Every third-party library, framework, and pretrained model used in this repository is listed below.

## Backend (Python)

| Library / Model | License | Purpose |
| --- | --- | --- |
| FastAPI | MIT | HTTP API framework, dependency injection, OpenAPI |
| Uvicorn | BSD-3-Clause | ASGI server for FastAPI |
| Pydantic v2 | MIT | Typed schemas, config, and LLM JSON validation |
| NumPy | BSD-3-Clause | Float32 embedding serialization and cosine similarity |
| NetworkX | BSD-3-Clause | In-memory derived graph view for claim traversals |
| sentence-transformers | Apache-2.0 | Local embedding pipeline wrapper |
| all-MiniLM-L6-v2 (pretrained model) | Apache-2.0 | 384-dim sentence embeddings for normalization and retrieval |
| httpx | BSD-3-Clause | HTTP client for Gemini/OpenAI APIs and FastAPI tests |
| python-dotenv | BSD-3-Clause | Loading `.env` files into Settings |
| PyYAML | MIT | Loading typed engine configuration from `backend/engine.yaml` |
| pytest | MIT | Unit and integration testing |

## Frontend (TypeScript / React)

| Library | License | Purpose |
| --- | --- | --- |
| React & React DOM | MIT | UI component rendering |
| Vite & @vitejs/plugin-react | MIT | Dev server and bundler |
| TypeScript | Apache-2.0 | Static typing |
| Tailwind CSS & @tailwindcss/vite | MIT | Utility CSS styling and CSS variable theming |
| tw-animate-css | MIT | CSS animation utilities for shadcn/ui |
| shadcn/ui patterns (clsx, tailwind-merge, class-variance-authority, @radix-ui/react-slot) | MIT | Composable UI primitives |
| lucide-react | ISC | Monoline UI icons |
| @xyflow/react | MIT | Interactive live memory graph canvas |
| dagre | MIT | Directed graph automatic layout |
| motion | MIT | UI transitions and live node animations |
| recharts | MIT | Confidence decay, trust history, and benchmark charts |
| zustand | MIT | Lightweight client UI state store |
| @tanstack/react-query | MIT | Server state fetching and caching |
| zod | MIT | Runtime validation of backend API responses |
| @playwright/test | Apache-2.0 | Headless Chrome end-to-end UI verification and screenshot capture |
| ESLint, @eslint/js, typescript-eslint, eslint-plugin-react-hooks, globals | MIT | Static linting for React and TypeScript frontend sources |

## Benchmarks (Isolated in `benchmarks/`)

| Library / Model | License | Purpose |
| --- | --- | --- |
| mem0ai (mem0 OSS) | Apache-2.0 | Benchmark baseline installed only inside `benchmarks/.venv-mem0`; never imported by core MemoryMesh backend |
| qdrant-client | Apache-2.0 | Local embedded vector store used by mem0 OSS default configuration during benchmarks |
