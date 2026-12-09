"""Build the factory's test image for a project after the human has seen what it installs."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv, stdin=sys.stdin, stdout=sys.stdout):
    """Show the plan, ask on a terminal, build only after a typed `yes`. Returns the exit code."""
    sys.path.insert(0, str(ROOT))
    from application.ports import SandboxError
    from infrastructure import container

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("--image", required=True)
    parser.add_argument("--dockerfile", default=str(container.DOCKERFILE))
    args = parser.parse_args(argv)

    def say(text):
        print(text, file=stdout)

    try:
        plan = container.build_plan(args.project, args.dockerfile)
        say(f"Base image: {plan.base}")
        say(f"Python minimum of the project: {plan.python[0]}.{plan.python[1]}")
        say("Packages to install: " + ", ".join([*plan.dependencies, "pytest", "mutmut"]))
        if plan.test_dependencies:
            say("Test group packages (from the project's [dependency-groups] test): "
                + ", ".join(plan.test_dependencies))
        say(f"Image: {args.image}\nLabel: {plan.label}")
        say("The build downloads the base image and these packages from the internet.")
        if not stdin.isatty():
            say("Not building: there is no terminal to ask on. Run this command yourself.")
            return 1
        say("Type 'yes' to build: ")
        if stdin.readline().strip() != "yes":
            say("Not building.")
            return 1
        container.build(args.project, args.image, args.dockerfile)
    except SandboxError as exc:
        say(f"Not built: {exc}")
        return 1
    say(f"Built {args.image}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
