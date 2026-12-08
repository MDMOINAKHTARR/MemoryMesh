# Third-Party Libraries and Models

MemoryMesh core engine code (claim extraction orchestration, normalization, conflict classification, deterministic decision rules, Beta trust model, temporal `as_of` retrieval, and dependency recheck propagation) is written from scratch. No third-party source code is copied or forked into this repository.

Every third-party library, framework, and pretrained model used in this repository is listed below.

## Backend (Python)

| Library / Model | Version | License | How It Is Used |
| --- | --- | --- | --- |
| FastAPI | 0.165.1 | MIT | HTTP API framework, dependency injection, OpenAPI |
| Uvicorn | 0.55.0 | BSD-3-Clause | ASGI server for FastAPI |
| Pydantic v2 | 2.14.4 | MIT | Typed schemas, config validation, and LLM JSON validation |
| NumPy | 2.4.6 | BSD-3-Clause | Float32 embedding serialization and cosine similarity |
| NetworkX | 3.6.1 | BSD-3-Clause | In-memory derived graph view for claim traversals |
| sentence-transformers | 6.3.0 | Apache-2.0 | Local embedding pipeline wrapper |
| all-MiniLM-L6-v2 (pretrained model) | HuggingFace | Apache-2.0 | 384-dim sentence embeddings for normalization and retrieval |
| httpx | 0.29.0 | BSD-3-Clause | HTTP client for Gemini/OpenAI APIs, SDK, and FastAPI tests |
| python-dotenv | 1.2.4 | BSD-3-Clause | Loading `.env` files into Settings |
| PyYAML | 6.0.4 | MIT | Loading typed engine configuration from `backend/engine.yaml` |
| pytest | 9.2.0 | MIT | Unit and integration testing |

## Frontend (TypeScript / React)

| Library | Version | License | How It Is Used |
| --- | --- | --- | --- |
| React & React DOM | ^19.1.0 | MIT | UI component rendering |
| Vite & @vitejs/plugin-react | ^6.3.5 / ^4.5.0 | MIT | Dev server and production bundler |
| TypeScript | ~5.8.3 | Apache-2.0 | Static typing |
| Tailwind CSS & @tailwindcss/vite | ^4.1.7 | MIT | Utility CSS styling and CSS variable theming |
| tw-animate-css | ^1.3.0 | MIT | CSS animation utilities for shadcn/ui |
| shadcn/ui patterns (clsx, tailwind-merge, class-variance-authority, @radix-ui/react-slot) | ^2.1.1 / ^3.3.0 / ^0.7.1 / ^1.2.3 | MIT | Composable UI primitives |
| lucide-react | ^0.511.0 | ISC | Monoline UI icons |
| @xyflow/react | ^12.6.0 | MIT | Interactive live memory graph canvas |
| dagre | ^0.8.5 | MIT | Directed graph automatic layout |
| motion | ^12.12.0 | MIT | UI transitions and live node animations |
| recharts | ^2.15.3 | MIT | Confidence decay, trust history, and benchmark charts |
| zustand | ^5.0.5 | MIT | Lightweight client UI state store |
| @tanstack/react-query | ^5.76.0 | MIT | Server state fetching and caching |
| zod | ^3.25.0 | MIT | Runtime validation of backend API responses |
| @playwright/test | devDependency | Apache-2.0 | Headless Chrome end-to-end UI verification and screenshot capture |
| ESLint, @eslint/js, typescript-eslint, eslint-plugin-react-hooks, globals | devDependencies | MIT | Static linting for React and TypeScript frontend sources |

## Benchmark Baseline (Separate Environment)

| Library | License | How It Is Used |
| --- | --- | --- |
| mem0ai (mem0 OSS) | Apache-2.0 | Isolated benchmark baseline in `benchmarks/.venv-mem0` (`benchmarks/requirements-mem0.txt`); never imported by core MemoryMesh |
