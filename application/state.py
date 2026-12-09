from typing import TypedDict


class State(TypedDict, total=False):
    project: str
    feature: str
    request: str
    questions: list[str]
    answers: list[dict]
    spec_path: str
    tasks: list[dict]
    merged: list[str]
    current: dict
    branch: str
    base: str | None
    committed: list[str]
    paths: list[str] | None
    sources: list[str]
    code_report: dict
    mutation_score: float
    baseline: dict[str, str | None]
    attempts: dict[str, int]
    report: dict | None
    comment: str | None
    summary: dict
    pr: str
    next: str
    usage: dict[str, int]
    usage_detail: dict[str, list[dict]]  # per stage: provider, model, input/output (None: unknown)
    status: str
    reason: str
    pause_category: str  # the ErrorCategory of a provider pause, never client text
    resume_at: str | None
    profile: dict  # RunProfile.to_dict(): chosen at start, never changed by the graph
