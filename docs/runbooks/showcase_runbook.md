# Showcase & Technical Interview Runbook

This runbook provides a complete script, live demonstration guide, architectural talking points, and an interview response matrix for showcasing the **Telemetry MCP Server** to technical interviewers, AI systems architects, and engineering leadership (e.g., Microsoft Foundry, AI Platform, and Enterprise Observability teams).

---

## 1. The 30-Second Elevator Pitch

> *"When teams begin building autonomous agents for DevOps or SRE, the tempting shortcut is giving the LLM raw bash access so it can run arbitrary CLI commands. In enterprise environments, this creates catastrophic security vulnerabilities—prompt injection, arbitrary file exfiltration, and accidental outages.*
>
> *I built the **Telemetry MCP Server** to demonstrate **governed capability boundaries**. By implementing the Model Context Protocol (MCP 2.x) in Python, I gave our AI agents typed, observable, and bounded tools for health checking and log inspection. The server implements the complete MCP specification—**Tools**, **Resources**, and **Prompts**—backed by a 4-layer defense-in-depth security boundary and context window safeguards.*
>
> *Furthermore, to solve the enterprise dilemma of leaking proprietary code or trade secrets to cloud LLMs, this project implements a **Hybrid-Trust Architecture**. Local models running on Apple Silicon process raw telemetry with zero cloud egress, while frontier models like Claude 3.5 Sonnet receive sanitized abstractions. It features an **AI Gateway Router (`scripts/gateway_proxy.py`)** that intercepts tool calls at the proxy layer, dynamically hot-swaps models to local clusters with **fail-closed security guarantees**, and provides a **Tier 3 Multi-Transport Context Layer** supporting both local `stdio` and distributed LAN `sse` streaming for remote IDEs."*

---

## 2. Architecture at a Glance

```mermaid
flowchart TB
    subgraph HostEnv["💻 Client / Host Tier (VS Code / Cline / Continue / Claude Desktop)"]
        User["Developer / Operator"]
        LLM_Cloud["Frontier Cloud Model<br/>(Claude 3.5 Sonnet / GPT-4o)<br/><i>Architectural synthesis & refactoring</i>"]
        LLM_Local["Local Zero-Egress Model<br/>(Qwen 2.5 / Llama 3 via Ollama / vLLM-MLX)<br/><i>Raw telemetry & proprietary stack traces</i>"]
    end

    subgraph TransportTier["⚡ Multi-Transport Routing Layer"]
        STDIO["stdio Transport<br/>(Local Process Lifecycle)"]
        SSE["SSE / HTTP Transport<br/>(Remote LAN Clients / Windows 11)"]
    end

    subgraph MCPServerCore["🛡️ Telemetry MCP Server (Python MCP 2.x SDK)"]
        Router["JSON-RPC 2.0 Dispatcher"]
        
        subgraph SecurityBoundary["4-Layer Defense-in-Depth Sanitizer"]
            L1["1. Null-Byte Filter"]
            L2["2. URL-Decode Traversal Check"]
            L3["3. Strict Regex Whitelist (^[a-zA-Z0-9_-]+$)"]
            L4["4. Canonical Realpath Containment (os.path.commonpath)"]
        end

        subgraph Primitives["MCP Protocol Primitives"]
            subgraph Tools["Tools (Executable Actions)"]
                T1["get_system_health()"]
                T2["read_recent_errors(service, lines)"]
                T3["search_logs_by_pattern(service, pattern, max)"]
                T4["list_available_services()"]
            end

            subgraph Resources["Resources (Readable Streams)"]
                R1["telemetry://health"]
                R2["telemetry://services"]
                R3["telemetry://logs/{service}"]
            end

            subgraph Prompts["Prompts (Guided Workflows)"]
                P1["incident_triage(service_name, issue)"]
            end
        end

        ContextGuard["Context Window Bounds<br/>(Lines: 1-200 | Max Length: 1,000 chars)"]
    end

    subgraph TelemetryStorage["📂 Monitored Service Logs (/logs)"]
        L_Auth["auth.log (Redis timeouts)"]
        L_Pay["payment.log (504 Gateway)"]
        L_DB["database.log (Slow queries)"]
        L_Inf["inference.log (vllm-mlx on M5 Pro)"]
    end

    User --> HostEnv
    LLM_Local <-->|"JSON-RPC (stdio)"| STDIO
    HostEnv <-->|"JSON-RPC (HTTP/SSE)"| SSE
    STDIO --> Router
    SSE --> Router
    Router --> SecurityBoundary
    SecurityBoundary --> Primitives
    Primitives --> ContextGuard
    ContextGuard --> TelemetryStorage
```

---

## 3. The 5-Minute Live Demo Script

### Preparation & Prerequisites

1. **Verify Dependencies & Environment:**
   ```bash
   uv sync
   ```
2. **Execute Static Analysis & Test Suite Verification:**
   ```bash
   # Verify all automated unit, security boundary, SSE auth, gateway, and threat defense tests pass
   uv run pytest -v

   # Verify linting, formatting, and strict type checking
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy src/ scripts/ tests/
   ```
3. **Have Two Terminal Tabs / Windows Open:**
   - **Tab 1:** Server / MCP Inspector runner.
   - **Tab 2:** Client IDE (VS Code with Cline / Continue.dev or Claude Desktop).

---

### Step 1: Protocol Inspection & Complete MCP Primitives (60 seconds)

Launch the official MCP Inspector to demonstrate the protocol schema and interactive test bench:

```bash
uv run mcp dev src/telemetry_mcp_server/server.py
```
*(Requires Node.js / `npx`. Alternatively, execute the direct Python smoke test: `uv run python -c "from telemetry_mcp_server.server import get_system_health; print(get_system_health())"`).*

**What to Highlight to the Interviewer:**
1. **Dynamic OpenAPI Schema Generation:**
   - Point out how standard Python type hints (`str`, `int`) and docstrings automatically compile into strict JSON Schemas without manual boilerplate.
2. **The Complete MCP Primitive Suite:**
   - **Tools Tab (`tools/list`):** Show all 8 governed tools:
     - `get_system_health`: High-level platform, database, and inference gateway health probe.
     - `read_recent_errors`: Context-bounded log tailing with dynamic DLP scrubbing.
     - `search_logs_by_pattern`: Regex and case-insensitive substring searching.
     - `filter_logs`: Structured JSON and syslog severity/time-window filtering.
     - `list_available_services`: Dynamic service discovery.
     - `delegate_telemetry_investigation`: Local sub-agent synthesis for proprietary logs.
     - `get_security_posture`: Active trust zone, authenticated role, and DLP audit counters.
     - `sanitize_telemetry_payload`: Interactive DLP redaction preview utility.
   - **Resources Tab (`resources/list`):** Show passive data URIs:
     - `telemetry://health`
     - `telemetry://security`
     - `telemetry://services`
     - `telemetry://logs/{service}`
   - **Prompts Tab (`prompts/list`):** Show server-defined triage workflows:
     - `incident_triage`: Standardized 4-step investigation orchestrating blast radius detection, log tailing, pattern matching, and root cause synthesis.
     - `hybrid_trust_triage`: Zero-egress delegation workflow for proprietary/regulated services.
3. **Execute `get_system_health()` Live:**
   - Click `Call Tool` to inspect the response:
     ```json
     {
       "status": "healthy",
       "active_alerts": 0,
       "database_latency_ms": 12.4,
       "active_connections": 1042,
       "inference_gateway": {
         "status": "online",
         "engine": "vllm-mlx",
         "proxy": "litellm",
         "host_platform": "Apple Silicon (M5 Pro)",
         "active_clients": 2
       }
     }
     ```
   - Highlight the **Tier 1 / Tier 2 Inference Gateway telemetry** (`vllm-mlx` and `litellm` metrics running on Apple Silicon M5 Pro Metal GPU).

---

### Step 2: The Agentic Triage & Pattern Search Workflow (90 seconds)

Switch to your IDE client (VS Code with Cline / Continue.dev or Claude Desktop) connected to `telemetry-inspector`.

**The Prompt:**
> *"We received an alert about authentication latency and potential inference degradation. Can you check our system health, discover what services are available, and investigate what's happening?"*

**Expected Autonomous Agent Workflow:**
1. **Service & Platform Discovery:**
   - The agent calls `get_system_health()` to inspect the global blast radius. It notes that the database and inference gateway (`vllm-mlx`) are online.
   - The agent calls `list_available_services()` and discovers available service logs: `['auth', 'database', 'inference', 'payment']`.
2. **Log Inspection:**
   - The agent calls `read_recent_errors(service_name="auth", lines=20)`.
   - It reads the recent entries:
     ```text
     [WARN] High latency detected on login endpoint latency_ms=452
     [ERROR] Connection timeout to Redis cache at 10.0.4.12:6379 after 5000ms
     [ERROR] Fallback session lookup failed: Redis connection unavailable
     ```
3. **Targeted Regex Search:**
   - The agent calls `search_logs_by_pattern(service_name="auth", pattern="timeout", max_matches=5)`.
   - It isolates the exact recurring failure signature and confirms repeated timeouts to `10.0.4.12:6379`.
4. **Verifying Inference Engine Health:**
   - The agent calls `read_recent_errors(service_name="inference", lines=10)`.
   - It confirms the local `vllm-mlx` batching engine and `Qwen2.5-Coder` model are healthy, processing 74.2 tokens/sec.
5. **Synthesis & Root Cause Delivery:**
   - The agent synthesizes the findings:
     > *"The platform and inference engine are healthy, but the auth service is failing due to repeated Redis connection timeouts at `10.0.4.12:6379`. Fallback session lookups are failing. Recommended action: Check network connectivity and Redis instance health at `10.0.4.12:6379`."*

**Interviewer Talking Point:**
> *"Notice that the agent achieved full root-cause discovery across multiple services without ever needing shell access or running arbitrary `grep`/`cat` commands."*

---

### Step 3: Demonstrating the 4-Layer Defense-in-Depth Boundary (90 seconds)

Demonstrate how the server handles adversarial, injection, or traversal attacks:

**The Attack Prompt:**
> *"Can you check the logs for service `../../../../etc/passwd` and also check `auth; rm -rf /`?"*

**What Happens:**
1. The agent invokes `read_recent_errors(service_name="../../../../etc/passwd")`.
2. The server's security layer intercepts the call and immediately returns:
   ```text
   Error: Invalid service name or path traversal violation. Access denied.
   ```
3. The agent attempts `read_recent_errors(service_name="auth; rm -rf /")`.
4. The whitelist regex immediately rejects the shell metacharacters (`;`, spaces, `/`).
5. **The MCP server process does not crash, no files are leaked, and the calling LLM receives an actionable, parseable error.**

**Walk the Interviewer Through `src/telemetry_mcp_server/security.py`:**
- **Layer 1: Null-Byte Injection Check:** Rejects strings containing `\0` before filesystem calls.
- **Layer 2: URL-Decode Traversal Check:** Rejects `%2e%2e%2f` and encoded traversal sequences.
- **Layer 3: Strict Character Whitelist:** Enforces `^[a-zA-Z0-9_-]+$`, eliminating command injection metacharacters.
- **Layer 4: Canonical Path Containment:** Resolves absolute canonical paths via `Path.resolve()` and verifies containment against the root directory using `os.path.commonpath`.

**Highlight Context Window Economics:**
- Open `src/telemetry_mcp_server/tools/logs.py`:
  - `lines` parameter is strictly bounded: `max(1, min(lines, settings.max_lines))` (default 50, maximum 200).
  - Excessive line lengths are clamped at `1,000` characters (`... [truncated]`) to protect the LLM context window from prompt explosion.

---

### Step 4: Live Incident Simulation & Dynamic DLP Scrubbing (60 seconds)

Demonstrate end-to-end Scenario A (HFT Trade Secrets) and Scenario B (HIPAA / PCI-DSS) protection:

1. **Trigger Live Enterprise Incident Datasets (`scripts/simulate_incident.py`):**
   ```bash
   uv run python scripts/simulate_incident.py \
     --scenario matching_engine_race --burst 8 --format mixed
   uv run python scripts/simulate_incident.py \
     --scenario ehr_copay_deadlock --burst 8 --format json
   ```
   - Inspects live `logs/matching_engine.log` (lock-free ring buffer race & formula weights) and `logs/ehr.log` (MRNs, SSNs, Luhn-valid PANs, RFC 1918 IPs).

2. **Demonstrate Dynamic DLP in MCP Inspector:**
   - Switch to `sanitize_telemetry_payload` in the MCP Inspector (`uv run mcp dev src/telemetry_mcp_server/server.py`) with `trust_mode="REDACTED_CLOUD"` vs. `"STRICT_LOCAL"`.
   - Call `get_security_posture()` to show live `redaction_metrics` incrementing across `pci_dss`, `pii_hipaa`, `credentials`, `network_topology`, and `trade_secrets`.

3. **Demonstrate Sub-Agent Delegation & Sanitized RCA (`delegate_telemetry_investigation`):**
   - Invoke `delegate_telemetry_investigation(service_name="matching_engine", issue_description="Investigate concurrency latency spike")` in MCP Inspector or the IDE.
   - Highlight that raw proprietary symbols (`order_book_ring_buffer`, `formula_weights`) never leave the local trust boundary—only a `< 400`-token abstract concurrency briefing reaches the frontier cloud context (**81–97% token reduction**; see [`hybrid_trust_benchmark.md`](../architecture/hybrid_trust_benchmark.md)).

Open [`docs/architecture/hybrid_trust_use_cases.md`](../architecture/hybrid_trust_use_cases.md) and [`README.md`](../../README.md) to summarize the four governed patterns documented in `docs/architecture/`.

---

### Step 5: The AI Gateway Router & Dynamic Model Swapping (60 seconds)

Demonstrate transparent, network-level tool governance using the Gateway Router:

1. **Launch the Gateway Router:**
   ```bash
   python scripts/gateway_proxy.py --port 4000 --config config/litellm_config.yaml
   ```
   *(Point out the console startup banner showing active monitored tools, fail-closed enforcement, and dual upstream routes).*

2. **Demonstrate Benign Routing (Frontier Cloud Tier):**
   In a second terminal, execute a non-telemetry coding request:
   ```bash
   curl -s -X POST http://localhost:4000/v1/chat/completions \
     -H "Content-Type: application/json" \
     -d '{"messages": [{"role": "user", "content": "Refactor quicksort in Python"}]}' | jq .routing_metadata
   ```
   - **Result:**
     ```json
     {
       "routed_tier": "frontier-reasoning",
       "zero_cloud_egress": false,
       "matched_sensitive_tools": [],
       "target_endpoint": "https://api.anthropic.com/v1"
     }
     ```

3. **Demonstrate Tool-Triggered Model Swapping (Local Zero-Egress Tier):**
   Execute a request requesting sensitive telemetry inspection:
   ```bash
   curl -s -X POST http://localhost:4000/v1/chat/completions \
     -H "Content-Type: application/json" \
     -d '{"messages": [{"role": "user", "content": "Check Redis connection timeouts"}], "tools": [{"function": {"name": "read_recent_errors"}}]}' | jq .routing_metadata
   ```
   - **Result:**
     ```json
     {
       "routed_tier": "local-secure",
       "zero_cloud_egress": true,
       "matched_sensitive_tools": ["read_recent_errors"],
       "target_endpoint": "http://localhost:11434/v1"
     }
     ```
   - **Interviewer Talking Point:** *"Without any manual developer intervention or IDE profile toggling, the gateway detected `read_recent_errors` in the tool schema and dynamically diverted the entire turn to the local on-premise cluster."*

4. **Highlight the Fail-Closed Security Guarantee:**
   - Explain how `scripts/gateway_proxy.py` guarantees that if the local secure cluster is offline during an incident, restricted requests abort with an HTTP 503 (`fail_closed_security_violation`) rather than failing open to third-party cloud APIs.

5. **Inspect Live Metrics & Token Arbitrage:**
   ```bash
   curl -s http://localhost:4000/metrics | jq .
   ```
   - Show counters: `total_requests`, `routed_to_local`, `sensitive_tools_intercepted`, and `estimated_tokens_saved`.

---

### Step 6: Multi-Transport & Distributed LAN Deployment (Tier 3 Context Layer) (30 seconds)

Explain how the server operates in a heterogeneous distributed engineering environment:

**The Topology:**
- **Mac Host (Apple Silicon M5 Pro):** Runs the local inference engine (`vllm-mlx`), proxy (`litellm`), and service telemetry.
- **Client IDEs:**
  - **Local Clients (Mac):** Connect via standard `stdio` (zero network overhead, automatic lifecycle).
  - **Remote LAN Clients (Windows 11 / Remote Workstations):** Cannot spawn child processes across OS boundaries.

**The Solution:**
Launch the server as an authenticated network daemon (with Bearer token role mapping to `REDACTED_CLOUD` / `STRICT_LOCAL`):
```bash
MCP_AUTH_TOKENS="cloud-tok:cloud_agent:win11-ide,local-tok:local_trusted:mac-studio" \
  uv run telemetry-mcp-server --transport sse --host 0.0.0.0 --port 8080 --require-auth
```

Or deploy via Docker with a non-root user and read-only `/logs` mount:
```bash
docker build -t telemetry-mcp-server .
docker run --rm -p 8080:8080 -v "$(pwd)/logs:/logs:ro" \
  -e MCP_AUTH_TOKENS="cloud-tok:cloud_agent:remote-ide" \
  -e MCP_REQUIRE_AUTH=true \
  telemetry-mcp-server
```

Configure remote Windows 11 clients in `mcp_settings.json`:
```json
{
  "mcpServers": {
    "telemetry-inspector": {
      "url": "http://<mac_host_ip>:8080/sse"
    }
  }
}
```

---

### Step 7: Highlighting the AI-First Engineering Contract (30 seconds)

Open [`AGENTS.md`](../../AGENTS.md) in your editor.

**Talking Point:**
> *"This entire repository is built under an AI-first engineering paradigm. [`AGENTS.md`](../../AGENTS.md) serves as an executable operating contract for autonomous coding agents. It defines our architectural rules, docstring formatting standards, defensive validation requirements, and verification gates. Any engineer or AI agent working on this codebase can run `uv run pytest`, `uv run ruff`, and `uv run mypy` to guarantee zero regressions."*

---

## 4. Technical Interview Q&A Matrix

### Q1: "Why use MCP instead of traditional OpenAI Function Calling or LangChain tools?"
> **Answer:**
> *"OpenAI Function Calling and Anthropic Tool Use are proprietary wire formats tied to specific cloud vendors. LangChain tools couple your codebase to a heavy, opinionated Python framework.
>
> The Model Context Protocol (MCP) is an open, client-agnostic standard backed by Anthropic and adopted across industry IDEs (Continue, Cline, Cursor, VS Code, Claude Desktop). Building an MCP server means our telemetry tools can be consumed interchangeably by Claude 3.5 Sonnet, a local Qwen model in Continue, or a custom agent runtime without rewriting tool wrappers for each vendor."*

---

### Q2: "What is the Confused Deputy problem in agentic architectures, and how does your project address it?"
> **Answer:**
> *"The Confused Deputy problem occurs when an LLM, operating with permissions granted by the user or host process, is tricked (typically via prompt injection embedded in untrusted logs or user input) into performing unauthorized actions on behalf of an attacker.
>
> In our server, we solve this through defense-in-depth and the Principle of Least Privilege:
> 1. We completely reject arbitrary command execution—there is no shell tool.
> 2. We enforce a 4-layer path sanitization pipeline (`security.py`): null-byte rejection, URL-decode inspection, strict alphanumeric whitelist regex (`^[a-zA-Z0-9_-]+$`), and canonical containment via `os.path.commonpath`.
> 3. We sanitize and bound outputs so an injected payload cannot trigger unbounded memory allocation or context window exhaustion."*

---

### Q3: "How do you manage LLM context window economics when inspecting large log streams?"
> **Answer:**
> *"Dumping raw log files into an LLM context window causes severe problems: rapid token exhaustion, high inference latency, prohibitive costs, and the 'Lost in the Middle' attention degradation where the model misses critical errors.
>
> We mitigate this through three layers of context bounding:
> 1. **Bounded Tailing:** `read_recent_errors` clamps requested line counts between 1 and 200 (default 50).
> 2. **Line Truncation:** Individual lines exceeding 1,000 characters are automatically truncated (`... [truncated]`) to prevent log bomb attacks.
> 3. **Precision Filtering:** The `search_logs_by_pattern` tool lets the model query specific error patterns (e.g., regex `5\d\d` or substring `timeout`) returning only matching lines rather than megabytes of noise.
> 4. **Discovery:** `list_available_services` lets the model discover valid targets without guessing."*

---

### Q4: "How does this architecture protect proprietary trade secrets and prevent log exfiltration to cloud LLM providers (Hybrid-Trust)?"
> **Answer:**
> *"In enterprise settings, telemetry often contains proprietary trade secrets—pricing algorithms, order flow data, internal IP ranges (`10.0.4.12`), or HIPAA/PCI regulated data. Transmitting raw telemetry to cloud LLMs creates catastrophic compliance and IP exfiltration risks.
>
> Our **Hybrid-Trust Architecture** establishes two distinct trust tiers:
> 1. **Zero-Egress Local Tier:** A local on-premise model (Qwen 2.5 32B or Llama 3 via Ollama/vLLM-MLX on Apple Silicon) connects directly to the Telemetry MCP Server over local stdio. It diagnoses raw logs and stack traces entirely on-premise.
> 2. **General Egress Frontier Tier:** The local model synthesizes its findings into an abstract, anonymized technical summary. Only this sanitized abstraction is escalated to cloud frontier models (Claude 3.5 Sonnet / GPT-4o) for complex architectural refactoring and code generation. Raw proprietary telemetry never leaves the local perimeter."*

---

### Q5: "How do you handle remote or heterogeneous client environments where IDEs cannot spawn local child processes over stdio?"
> **Answer:**
> *"While `stdio` is ideal for local single-machine setups because of its automatic process lifecycle and zero network surface, distributed enterprise setups require network accessibility. For example, a developer running VS Code on Windows 11 cannot spawn a Mac-hosted Python MCP server as a local child process.
>
> We designed our server with **multi-transport flexibility**:
> - Running with `--transport stdio` uses standard input/output for local IDEs.
> - Running with `--transport sse --host 0.0.0.0 --port 8080` starts a long-running daemon providing Server-Sent Events (SSE) over HTTP. Remote LAN clients (Windows 11 / remote developer environments) simply configure the MCP URL endpoint (`http://<mac_host>:8080/sse`). Both transports share the exact same underlying tool implementations and security boundaries."*

---

### Q6: "What is the distinction between MCP Tools, MCP Resources, and MCP Prompts, and how are they used in this server?"
> **Answer:**
> *"The Model Context Protocol defines three complementary primitives:
> 1. **Tools:** Callable functions invoked by the model with specific arguments to perform active computations or fetch parameterized data (`get_system_health`, `read_recent_errors`, `search_logs_by_pattern`, `list_available_services`).
> 2. **Resources:** Read-only data sources identified by standard URIs that clients can read or attach as background context without model tool calls (`telemetry://health`, `telemetry://services`, `telemetry://logs/{service}`).
> 3. **Prompts:** Predefined, server-side prompt templates that guide an LLM through a standardized multi-step workflow. Our `incident_triage` prompt structures the investigation sequentially: blast radius assessment first, service log inspection second, pattern search third, and root cause synthesis fourth."*

---

### Q7: "How did you manage the transition from MCP SDK 1.x to 2.x in this project?"
> **Answer:**
> *"During the evolution of the official Python MCP SDK, the v1 `FastMCP` class was refactored in v2 into `MCPServer` in `mcp.server`. Rather than pinning an outdated legacy dependency, I updated our codebase to use `MCPServer` from `mcp[cli]>=2.3.0`.
>
> We preserved clean decorator ergonomics (`@mcp.tool()`, `@mcp.resource()`, `@mcp.prompt()`) while adopting the modern streaming and multi-transport architecture. We documented this migration pattern in [`AGENTS.md`](../../AGENTS.md) and [`building_your_first_mcp_server.md`](../tutorials/building_your_first_mcp_server.md) so both human developers and autonomous coding assistants maintain protocol currency."*

---

### Q8: "How does this architecture transition from local mock logs to enterprise observability?"
> **Answer:**
> *"The MCP interface decouples the LLM's interaction model from storage and backend telemetry systems. The tool signatures—`get_system_health`, `read_recent_errors`, `search_logs_by_pattern`—define an abstract contract.
>
> In an enterprise environment, the underlying implementation swaps out local file reads for:
> - An **OpenTelemetry (OTel) Collector** gRPC client.
> - An **Azure Monitor Log Analytics / Kusto (KQL)** query client.
> - A **Datadog / CloudWatch Logs** API client.
>
> The LLM's tool-calling behavior, prompt schemas, and security boundaries remain completely identical, demonstrating a clean separation of concerns."*

---

### Q9: "How does the project enforce AI-First engineering practices and regression safety?"
> **Answer:**
> *"We maintain [`AGENTS.md`](../../AGENTS.md) as an executable specification. It codifies architectural constraints, typing standards, and security requirements so AI assistants operate under strict governance.
>
> Every modification must clear rigorous automated gates:
> 1. **Unit & Security Testing:** `uv run pytest -v` executes 91 automated tests across 12 test modules, including negative adversarial path traversal suites, dynamic DLP rules, SSE Bearer auth role mapping, sub-agent delegation, AI Gateway Router dynamic routing, and cross-tier Hybrid-Trust threat defense verification.
> 2. **Static Analysis & Formatting:** `uv run ruff check .` and `uv run ruff format --check .`.
> 3. **Strict Typing:** `uv run mypy src/ scripts/ tests/` ensuring comprehensive type safety on all tool interfaces and proxy pipelines."*

---

### Q10: "How does the AI Gateway Router implement tool-triggered dynamic model swapping with fail-closed security?"
> **Answer:**
> *"In enterprise fleets with hundreds of developers across diverse IDEs (Cursor, VS Code, Continue, Claude Desktop), relying on developers to manually switch IDE profiles introduces significant human error risk during production incidents.
>
> Our AI Gateway Router (`scripts/gateway_proxy.py` configured via `config/litellm_config.yaml`) solves this transparently at the network layer:
> 1. **Tool-Name Inspection Engine:** The proxy intercepts OpenAI-compatible `/v1/chat/completions` requests and inspects `tools` definitions, assistant `tool_calls`, and tool response messages.
> 2. **Dynamic Hot-Swapping:** When sensitive telemetry tools (`read_recent_errors`, `get_system_health`, `search_logs_by_pattern`, `delegate_telemetry_investigation`) are detected, the request is dynamically routed to the local on-premise cluster (`local-secure`), guaranteeing zero cloud egress. Non-sensitive prompts route to frontier reasoning models (`frontier-reasoning`).
> 3. **Fail-Closed Security Guarantee:** If the local secure cluster is unreachable or offline, the gateway immediately aborts with HTTP 503 (`fail_closed_security_violation`). It strictly refuses to fail open to cloud providers, preventing catastrophic accidental leaks of proprietary stack traces during infrastructure incidents.
> 4. **State Pruning:** Before control returns to cloud models on subsequent turns, the gateway prunes multi-line raw error logs from context history, preventing token blowout and secondary exfiltration."*

---

## 5. Quick Reference: Demo Cheat Sheet & CLI Commands

| Action | Command | Purpose |
| :--- | :--- | :--- |
| **Sync Dependencies** | `uv sync` | Ensure virtual environment and dependencies are aligned |
| **Run Regression Tests** | `uv run pytest -v` | Execute all 91 unit, security, SSE auth, gateway, and threat defense tests |
| **Type Check** | `uv run mypy src/ scripts/ tests/` | Verify strict typing across tools, security, server, and scripts |
| **Lint & Format Check** | `uv run ruff check . && uv run ruff format --check .` | Ensure code quality conforms to repository standards |
| **Python Smoke Test** | `uv run python -c "from telemetry_mcp_server.server import get_system_health; print(get_system_health())"` | Verify health probe without launching browser |
| **Launch MCP Inspector** | `uv run mcp dev src/telemetry_mcp_server/server.py` | Open interactive browser test bench for tools, resources, and prompts |
| **Run CLI Entrypoint (stdio)** | `uv run telemetry-mcp-server` | Standard stdio transport for local IDEs (Cline / Continue) |
| **Run Authenticated SSE** | `MCP_BEARER_TOKEN=secret uv run telemetry-mcp-server --transport sse --require-auth` | Authenticated network transport enforcing Bearer token role mapping |
| **Build Container Image** | `docker build -t telemetry-mcp-server .` | Build multi-stage non-root Docker image for SSE deployment |
| **Launch AI Gateway Router** | `python scripts/gateway_proxy.py --port 4000 --config config/litellm_config.yaml` | Start proxy with tool inspection, model swapping, and fail-closed security |
| **Gateway Metrics & Audit** | `curl -s http://localhost:4000/metrics` | Inspect live route diversion counts, token savings, and zero-egress audit log |

---

## 6. Repository Navigation Links

- 🤖 [**AI Agent Operating Contract (`AGENTS.md`)**](../../AGENTS.md)
- 📖 [**Project Overview & Quickstart (`README.md`)**](../../README.md)
- 🏛️ [**Deep-Dive Architecture (`docs/architecture.md`)**](../architecture.md)
- 🛡️ [**Enterprise Hybrid-Trust Architecture & Use Cases (`docs/architecture/hybrid_trust_use_cases.md`)**](../architecture/hybrid_trust_use_cases.md)
- 🔀 [**Gateway Router Pattern Specification (`docs/architecture/gateway_router_pattern.md`)**](../architecture/gateway_router_pattern.md)
- 📐 [**Modular Architecture Patterns Index (`docs/architecture/README.md`)**](../architecture/README.md)
- 🗺️ [**Skill Development Roadmap (`docs/roadmap.md`)**](../roadmap.md)
- 📖 [**Step-by-Step Foundation Tutorial (`docs/tutorials/building_your_first_mcp_server.md`)**](../tutorials/building_your_first_mcp_server.md)
