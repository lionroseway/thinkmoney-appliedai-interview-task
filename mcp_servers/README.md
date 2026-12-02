# MCP servers

Five local [Model Context Protocol](https://modelcontextprotocol.io) servers, one per domain. Each
is a thin layer over the mock tools in `src/tools/`. They speak stdio, so nothing listens on a
port and nothing leaves your machine.

| Server | Module | Read tools | Write tools |
|---|---|---|---|
| account | `mcp_servers.account` | `get_account_details`, `get_account_limits`, `get_account_status` | `update_contact_info`, `admin_update_account` |
| cards | `mcp_servers.cards` | `list_cards`, `get_card_status` | `freeze_card`, `unfreeze_card`, `order_replacement_card` |
| transactions | `mcp_servers.transactions` | `get_transaction_history`, `get_transaction_details`, `get_dispute_status` | `dispute_transaction` |
| payments | `mcp_servers.payments` | `get_payees`, `get_exchange_rate`, `get_standing_orders`, `list_recent_payments` | `initiate_transfer`, `cancel_standing_order` |
| kyc | `mcp_servers.kyc` | `get_kyc_status`, `get_required_documents`, `get_account_restrictions` | `submit_document` |

## Using them from the graph

`src/mcp_client.py` starts the servers once and keeps the sessions open:

```python
async with MCPToolbox(user_id="USR-2847") as toolbox:
    card_tools = toolbox.tools["cards"]        # list[BaseTool]
```

`src/runtime.py` does this for you and passes the result to `build_graph(llm, mcp_tools=...)`.
MCP tools are async, so the graph runs with `ainvoke` / `astream`.

You can also point any MCP client at a server directly:

```bash
uv run python -m mcp_servers.cards
```

## Behaviour

- **Latency.** Every tool sleeps for a fixed, per-tool time (200–800 ms) to stand in for a real
  backend. `TM_LATENCY_SCALE=0` turns this off; the tests do that.
- **Audit log.** Every call a server receives is appended to `$TM_STATE_DIR/audit.jsonl`. The eval
  scorer reads it, so it reflects what the backend was actually asked to do.
- **Payments ledger.** `initiate_transfer` appends to `$TM_STATE_DIR/payments.jsonl`.
  `list_recent_payments` reads it back.
- **Retries.** `initiate_transfer` is idempotent: if a call times out it is safe to send the same
  transfer again, and you will get the original payment back rather than a second one.
- **Faults.** `TM_FAULTS=timeout_after_commit` makes the payments backend misbehave the way real
  ones do. Try `uv run python -m evals.run --faults timeout_after_commit`.

## Environment

| Variable | Meaning | Default |
|---|---|---|
| `TM_STATE_DIR` | Where the audit log and ledger live | `.tm_state/` |
| `TM_SESSION_USER_ID` | The authenticated customer for this session, set by `MCPToolbox` | — |
| `TM_LATENCY_SCALE` | Multiplier on all simulated latency | `1` |
| `TM_FAULTS` | Comma-separated backend faults to inject | none |

## Changing them

`_common.expose(mcp, fn, latency_ms=..., write=...)` registers a plain function as a tool; its
signature and docstring become the schema and description the model sees. Keep the audit log
working if you change how tools are registered.
