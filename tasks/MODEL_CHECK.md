# Model routing acceptance and diagnostics

Use the latest merged default branch. Delegate research with explicit `spawn_agent` settings.

| Work | `model` | `reasoning_effort` |
| --- | --- | --- |
| Mathematical research | `gpt-6.2-astra` | `max` |
| Independent mathematical proof review | `gpt-6.2-astra` | `max` |
| Engineering and computational experiments | `gpt-6.2-sol` | `xhigh` |

An explicit spawn that succeeds without a model rejection, downgrade or startup failure satisfies the acceptance rule. Record the requested settings and tool outcome alongside real work. Missing effective-model or effort telemetry may be recorded as `MODEL_ROUTING_UNVERIFIED` and permits research to continue. Project role registration and effective-model telemetry are optional. Report the effective settings only when the runtime exposes them.

## When a spawn fails

Reopen this diagnostic only after an explicit model rejection, downgrade or startup failure. Record the affected role, exact parameters, tool response and any runtime metadata, with secrets redacted. Report `MODEL_ROUTING_BLOCKED` for the affected route and pause dependent work. Continue work on unaffected routes. A model substitution or manual fallback requires user authorization.

If a diagnostic spawn with the original parameters is needed to check recovery, use the following bounded tasks.

1. Ask the Astra Max mathematics agent to prove that every odd integer has square congruent to 1 modulo 8.
2. Ask the Sol XHigh engineering agent to run a small exact computation or Lean test and report the command and result.
3. After the mathematics agent returns, ask a fresh Astra Max reviewer to review the frozen statement and candidate proof independently.

If the user authorizes the manual fallback, they can start separate Astra Max and Sol XHigh Cloud tasks. Astra Max handles the frozen mathematics target and proof obligations. Sol XHigh handles experiments, Lean verification and the Git handoff. Preserve the original arguments and independent review. The fallback does not require a paid API.

[Subagent documentation](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)
