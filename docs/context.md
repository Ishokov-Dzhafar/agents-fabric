# Project context

Agents Fabric is a personal "dark factory". AI agents take a task from a Telegram message to a pull request. The human approves stages, merges and deploys.

## Status

The resumable CLI and LangGraph workflow are implemented in `domain/`, `application/`, `infrastructure/` and the entry points in `orchestrator/`. Its [package layers](architecture.md#package-layers) are checked by `make check`. `LocalPorts` integrates real `claude -p` role launches, host test and mutation runners, Git and GitHub operations. Offline tests exercise the workflow with fake ports and controlled subprocesses. A complete real-agent workflow remains unverified.

Security self-tests (`make selftest`) and role smoke evals (`make evals`) are available. Their full real-agent results remain unverified. Docker isolation, Telegram entry and earned auto-approval remain planned.

## Stack

Python, LangGraph, the official `claude -p` on a subscription, pytest, mutmut and `gh`. Docker isolation and a Telegram bot are planned integrations. The factory and the target project live in separate repositories. Pilot project `notes-backend` is a notes CRUD service using FastAPI and pytest, with in-memory storage now and PostgreSQL later.
