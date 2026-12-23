"""The stdio MCP server of the workflow tools and of the project rules resource.

Every tool result is a ToolResult envelope.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.server.mcpserver.resources import FunctionResource
from mcp.server.mcpserver.tools import Tool
from mcp.shared.exceptions import MCPError
from mcp_types import INTERNAL_ERROR, INVALID_PARAMS, CallToolResult, TextContent, ToolAnnotations
from pydantic import Field, create_model

from domain.agent import ToolResult
from domain.retrieval import EmbeddingPort
from infrastructure.mcp import workflows

RULES_URI = "repo://architecture-rules"


def _call_result(result: ToolResult) -> CallToolResult:
    text = workflows.encode(result)
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structured_content=vars(result), is_error=not result.ok,
    )


def _strict_tool(function: Callable[..., CallToolResult], annotations: ToolAnnotations) -> Tool:
    """An SDK tool that rejects unknown arguments instead of dropping them."""
    tool = Tool.from_function(function, annotations=annotations)
    model = tool.fn_metadata.arg_model
    strict = create_model(model.__name__, __base__=model, __cls_kwargs__={"extra": "forbid"})
    tool.fn_metadata.arg_model = strict
    tool.parameters = strict.model_json_schema(by_alias=True)
    return tool


class _WorkflowServer(MCPServer):
    async def call_tool(self, name, arguments, context=None):
        # The SDK's own error results carry exception text; only closed codes may go out.
        try:
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError:
            return _call_result(workflows.failure("internal_error"))
        except ToolError:  # arguments that fail the schema, or an unknown tool
            return _call_result(workflows.failure("invalid_input"))

    async def read_resource(self, uri, context=None):
        # The SDK's own "unknown resource" error repeats the requested URI.
        if str(uri) != RULES_URI:
            raise MCPError(INVALID_PARAMS, f"Unknown resource. Only {RULES_URI} can be read.")
        return await super().read_resource(uri, context)

    async def get_prompt(self, name, arguments=None, context=None):
        # No prompts are served; the SDK's own error repeats the name and logs a traceback.
        raise MCPError(INVALID_PARAMS, "Unknown prompt. This server has none.")


def create_server(
    project: Path, embedder: EmbeddingPort, *, context: workflows.WorkflowContext | None = None,
    run_tests_result: Callable[[], ToolResult] | None = None, run_id: str | None = None,
) -> MCPServer:
    """A server over the existing index of `project`; the model chooses none of these."""
    root = Path(project).resolve()
    state = context or workflows.WorkflowContext()
    runs = None if run_id is None else workflows.proposal_runs_dir(root, run_id)

    def search_code_and_adr(
        query: str,
        limit: Annotated[int, Field(strict=True, ge=1, le=10)] = 5,
        doc_type: Literal["code", "doc", "adr"] | None = None,
        component: str = "",
    ) -> CallToolResult:
        """Search the project's code, documents and ADRs. `component` is a top-level folder."""
        return _call_result(workflows.search_code_and_adr(
            state, root, embedder, query, limit, doc_type, component))

    def read_symbol_context(
        chunk_id: Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{32}$")],
        max_chars: Annotated[int, Field(strict=True, ge=1, le=8192)] = 4000,
    ) -> CallToolResult:
        """Read the current lines of a chunk that the latest search_code_and_adr returned."""
        return _call_result(workflows.read_symbol_context(state, root, chunk_id, max_chars))

    def run_readonly_check() -> CallToolResult:
        """Run the project's tests in the container. The project is not changed; a run is spent."""
        return _call_result(workflows.run_readonly_check(root, run_tests_result))

    def save_patch_proposal(
        content_markdown: Annotated[str, Field(strict=True)],
    ) -> CallToolResult:
        """Save a Markdown patch proposal, once per run, for the human. Nothing is applied."""
        return _call_result(workflows.save_patch_proposal(root, runs, run_id, content_markdown))

    def architecture_rules() -> str:
        text = workflows.read_architecture_rules(root)
        if text is None:
            raise MCPError(INTERNAL_ERROR, workflows.RULES_UNAVAILABLE,
                           {"error_code": "rules_unavailable"})
        return text

    rules = FunctionResource.from_function(
        architecture_rules, RULES_URI, name="architecture-rules",
        description=f"The project's architecture rules, from its {workflows.RULES_FILE}.",
        mime_type="text/markdown",
    )
    read_only = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True)
    tools = [_strict_tool(function, read_only)
             for function in (search_code_and_adr, read_symbol_context)]
    if run_tests_result is not None:
        # Read-only for the target tree only: each call spends the run quota.
        check = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=False)
        tools.append(_strict_tool(run_readonly_check, check))
    if run_id is not None:
        write = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False)
        tools.append(_strict_tool(save_patch_proposal, write))
    return _WorkflowServer(
        "factory-workflows", tools=tools, resources=[rules], subscriptions=False)
