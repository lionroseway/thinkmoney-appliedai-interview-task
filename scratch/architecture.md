# Architecture

What you built and why it is shaped this way. One or two pages. A diagram you drew beats a
paragraph; a Mermaid block or a photo of a sketch is fine.

## The system as submitted

- Diagram: agents, guardrails, MCP servers and how a customer message flows through them.
- Which agent can reach which tools.

## Where the controls live

For each control, say whether it is enforced by the model's instructions, by the graph, or by the
MCP server, and why you put it there.

| Control | Enforced where | Why there |
|---|---|---|
| Customer identity | | |
| Confirmation before high-value transfers | | |
| What happens when a tool fails or times out | | |
| What the customer is allowed to see | | |

## One request, end to end

Pick one request that changes something (a transfer, a card freeze) and trace it step by step:
what runs, in what order, what could run at the same time, and what must wait.

## Alternatives you turned down

At least two designs you considered and did not build, and what would make you change your mind.
