---
name: salesforce-architecture
description: Evaluate Salesforce solution architecture, including system boundaries, data ownership and volume, integration patterns, API contracts, Well-Architected trade-offs and decision records. Use for design reviews, configure-versus-code decisions, integration design and scalability questions.
---

# Architecture, design decisions, integrations and scalability

> Paths: `${CLAUDE_PLUGIN_ROOT}` is the FSL Powerhouse folder that holds `skills/`, `agents/`, `knowledge/` and `tools/` (in a clone or plugin install, two folders above this file), and `${CLAUDE_SKILL_DIR}` is the folder of this file. Claude Code fills them in. In other tools, resolve them from this file's location, or use the paths the FSL Powerhouse installer wrote.

Read `${CLAUDE_PLUGIN_ROOT}/knowledge/research-protocol.md`. From `${CLAUDE_PLUGIN_ROOT}/knowledge/sources.json`, select only the topics needed among architecture, platform, fsl-core, release. Follow links to the specific official page and record the verification date, applicability and environment. Ask for missing decisive evidence when it blocks a safe implementation.

Before proposing custom work, apply `${CLAUDE_PLUGIN_ROOT}/knowledge/standard-first.md`: trace what already runs with the `salesforce-dependency-map` skill, check standard features and existing components, and state the trade-off when custom work is still needed.

1. Capture observed system boundaries, data ownership, dependencies, volume, operational constraints and acceptance criteria. Mark assumptions explicitly.
2. Compare native configuration and extensibility options using Well-Architected dimensions. Document why the winning decision fits and specify failure handling, migration, monitoring and recovery.
3. Review transaction and integration patterns, API contracts, idempotency, access, release gates and licensing.
4. Produce a decision record with evidence links, alternatives, consequences, testing and follow-up work.

Return decisions and findings with source URLs, implementation evidence, checks performed and unresolved items.
