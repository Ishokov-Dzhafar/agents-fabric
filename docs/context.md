# Project context

Agents Fabric is a personal "dark factory". AI agents take a task from a Telegram message to a pull request. The human approves stages, merges and deploys.

## Status

The resumable CLI and LangGraph workflow are implemented in `domain/`, `application/`, `infrastructure/` and the entry points in `orchestrator/`. Its [package layers](architecture.md#package-layers) are checked by `make check`. `LocalPorts` integrates real `claude -p` role launches, a Docker container (no network, no token) for tests, mutation testing and the project's formatter, Git and GitHub operations. Offline tests exercise the workflow with fake ports and controlled subprocesses. A reviewer-only API client for Anthropic and OpenAI (stdlib `http.client`, no SDK) is implemented and tested offline; it was never run against a live API. A complete real-agent workflow remains unverified.

Security self-tests are available: `make selftest` (spends tokens; a full real-agent run is unverified) and `make selftest-container` (free; 4/4 on the pilot). Role smoke evals (`make evals`, 8/9 on the pilot) need the eval image. Docker isolation of test runs is delivered (epic E2, partial). Telegram entry and earned auto-approval remain planned.

## Stack

Python, LangGraph, the official `claude -p` on a subscription, pytest, mutmut and `gh`; Docker runs tests and mutmut. A Telegram bot is a planned integration. The factory and the target project live in separate repositories. Pilot project `notes-backend` is a notes CRUD service using FastAPI and pytest, with in-memory storage now and PostgreSQL later.
