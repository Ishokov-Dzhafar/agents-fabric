# Project context

Agents Fabric is a personal "dark factory". AI agents take a task from a Telegram message to a pull request. The human approves stages, merges and deploys.

## Status

Design phase. The orchestrator graph exists in `orchestrator/` and is tested with fake ports only. Real agents aren't wired in. Next is build step 0, the security self-test (design §12). Role evals (`make evals`) are written and tested offline; they haven't been run against a real model.

## Stack

Python, LangGraph, the official `claude -p` on a subscription, Docker, pytest + a mutation tool, a Telegram bot, `gh`. The factory and the target project live in separate repositories. Pilot project `notes-backend` is a notes CRUD service using FastAPI and pytest, with in-memory storage now and PostgreSQL later.
