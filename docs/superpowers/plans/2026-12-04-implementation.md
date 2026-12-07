# Gene Atlas Evidence Lab Implementation Plan

Goal: локальный учебный чат Ensembl/HPO с RAG, MCP, skills и проверяемыми ответами.
Architecture: Vue/FastAPI + Qdrant + SQLite; stdio MCP дочерний, network MCP отдельный; RouterAI только backend.
Spec: согласованное ТЗ из чата, сохранённое в docs/SPEC_RU.md.

## Global constraints
- Источники Ensembl/HPO, внешний Open Targets; учебные данные, без диагнозов и лечения.
- Ответы только по актуальным фрагментам; числа/коды/таблицы из MCP.
- allow/ask/deny, strict schemas, guard после внешнего чтения, JSONL и видимые остановки.
- Локальная поставка; публичное развёртывание только инструкция.

## Tasks
1. Repository and runnable Docker application. Verify health and persistence.
2. Versioned corpus, chunking, E5 embeddings, Qdrant search. Test deprecated filtering and idempotence.
3. Harness, registry, permission pause/resume, guards, JSONL. Test stop/deny/unknown/limits/privacy.
4. Two stdio tools, network tools, external MCP and skills. Test actual SDK calls, scripts and validation.
5. RouterAI multi-agent workflow and grounded response. Test citations, failure paths and live dependencies.
6. Vue interface and API. Browser-check history, search, permission, stop, inspector and export.
7. README, defense, requirements audit, clean Docker verification, final review and commits.

## Review focus
Untrusted source instructions; missing API key; late approval; corpus version drift; empty phenotype sets.
