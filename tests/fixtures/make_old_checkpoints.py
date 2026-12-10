"""Write tests/fixtures/checkpoints/pre_structured_outputs.sqlite with the code of OLD commits.

Not a test module: pytest does not collect it. It imports the graph, bootstrap and FakePorts of
an old checkout, so the checkpoints hold the state shape that code really wrote (EC-03).

Sources:
  865ac7dade6ffc3415ec89bbfea29eff8c6df002 (29270c5^, before the run profile, usage_detail and
      pause_category): thread pre-e5-review, waiting at the review gate.
  87d90f20fdb5d2c4c6269a582231b2f5df0ad333 (the last commit before Structured Outputs): thread
      old-review, waiting at the review gate, and thread old-paused, whose reviewer raised a
      transient AgentError (status waiting_provider).
Written with langgraph 1.2.24, langgraph-checkpoint 4.3.2, langgraph-checkpoint-sqlite 3.1.3.

Regenerate from the repository root (the shared venv; each old tree is a detached worktree):
  git worktree add --detach <tmp>/pre-e5 865ac7d
  git worktree add --detach <tmp>/pre-so 87d90f2
  venv/bin/python tests/fixtures/make_old_checkpoints.py <tmp>/pre-e5 <tmp>/runs
  venv/bin/python tests/fixtures/make_old_checkpoints.py <tmp>/pre-so <tmp>/runs
  mv <tmp>/runs/orchestrator.sqlite tests/fixtures/checkpoints/pre_structured_outputs.sqlite
  git worktree remove <tmp>/pre-e5 && git worktree remove <tmp>/pre-so
The project is "/p", so no machine path is saved.
"""
import os
import sys
from pathlib import Path

ACCEPT = {"decision": "accept", "comment": ""}
GATES_BEFORE_REVIEW = 4  # spec, tasks, tests, code


def review(summary):
    return {"summary": summary, "verdict": "approve", "blocking": [], "non_blocking": []}


def main(old_tree, out_dir):
    old_tree = str(Path(old_tree).resolve())
    sys.path[:0] = [old_tree, os.path.join(old_tree, "tests")]
    os.environ["FACTORY_RUNS_DIR"] = str(Path(out_dir).resolve())
    os.environ.pop("FACTORY_CALLER", None)
    from langgraph.types import Command
    from test_orchestrator_graph import FakePorts

    from application.agent import AgentError, ErrorCategory
    from application.state import State
    from infrastructure import bootstrap

    start = {"project": "/p", "feature": "short", "request": "make it"}
    if "profile" in State.__annotations__:  # what that code's `start` saved: the default profile
        from infrastructure.llm import config
        start["profile"] = config.resolve_profile(config.load_policy("/p")).to_dict()
        threads = {"old-review": review("old-review summary written at 87d90f2"),
                   "old-paused": AgentError("claude failed: unavailable (subtype=unknown, "
                                            "api_error_status=503)", None, 503,
                                            ErrorCategory.UNAVAILABLE)}
    else:
        threads = {"pre-e5-review": review("pre-e5-review summary written at 865ac7d")}
    for thread, reviewer in threads.items():
        ports = FakePorts(agents={("reviewer", "review"): [reviewer]})
        config_ = {"configurable": {"thread_id": thread}}
        with bootstrap.open_graph(ports) as graph:
            graph.invoke(start, config_)
            for _ in range(GATES_BEFORE_REVIEW):
                graph.invoke(Command(resume=ACCEPT), config_)
            state = graph.get_state(config_)
            print(thread, state.values.get("status"), [i.value["gate"] for i in state.interrupts])


if __name__ == "__main__":
    main(*sys.argv[1:])
