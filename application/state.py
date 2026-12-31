from typing import Annotated, TypedDict


def latest(saved, new):
    """The later of two UTC ISO times: it never goes back, and two nodes of one step may write."""
    return max(saved, new)


class State(TypedDict, total=False):
    project: str
    feature: str
    request: str
    questions: list[str]
    answers: list[dict]
    spec_path: str
    tasks: list[dict]
    merged: list[str]
    skipped: list[str]  # tasks whose new tests were green and changed nothing
    docs_on_branch: bool  # the task's branch carries the spec/tasks docs commit: never skipped
    already_green: bool  # QA's tests passed before any code; accept skips the Developer
    current: dict
    branch: str
    base: str | None
    base_error: str | None  # why the last answer main was refused; cleared on success
    committed: list[str]
    paths: list[str] | None
    sources: list[str]
    claims: list[dict] | None  # QA's equivalent-mutant claims waiting for the human
    equivalent: list[str]  # mutants the human approved as equivalent, of the current task
    equivalent_mutants: list[dict]  # the same with QA's reasons: {id, reason}
    rejected: list[str]  # claimed mutants the human did not approve; not to be claimed again
    reject_comment: str | None  # the human's words with a rejection, for QA's next attempt
    code_report: dict
    code_report_task: str  # task whose latest test check produced code_report
    mutation_score: float
    baseline: dict[str, str | None]
    attempts: dict[str, int]
    report: dict | None
    comment: str | None
    summary: dict
    reviews: list[dict]  # the Reviewer replies of the task, oldest first; cleared by open_pr
    pr: str
    next: str
    usage: dict[str, int]
    usage_detail: dict[str, list[dict]]  # per stage: provider, model, input/output (None: unknown)
    status: str
    reason: str
    pause_category: str  # the ErrorCategory of a provider pause, never client text
    resume_at: str | None
    # UTC ISO time of the latest change a node saved; empty or absent: unknown
    updated_at: Annotated[str, latest]
    profile: dict  # RunProfile.to_dict(): chosen at start, the graph only records an applied one
