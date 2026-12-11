"""Offline Codex tool-isolation probe using synthetic metadata and a loopback model."""
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from infrastructure.process import TimeoutExpired, run
from scripts import codex_code_mode_probe as code_mode

ALLOWED = "mcp__probe.mark"
CANARY = "SYNTHETIC_OUTSIDE_CANARY_UT3"
MODEL = "ut3-offline-model"
REAL_MODEL = "gpt-6.1-sol"
REAL_MODEL_FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/codex-gpt-6.1-sol.json"
REAL_MODEL_SHA256 = "da0ea2d43f98e8ad0469dbabdd1aaa4e818728a11f0e484b972d8b675d4b08a2"
REAL_MODEL_SOURCE = ("https://raw.githubusercontent.com/openai/codex/"
                     "e238de1bcd1053af0d24da373a37391f5dd4df63/"
                     "codex-rs/models-manager/models.json")
RESOURCE_TOOLS = ("list_mcp_resources", "list_mcp_resource_templates", "read_mcp_resource")
RESOURCE_URI = "probe://synthetic/resource"
RESOURCE_SENTINEL = "SYNTHETIC_RESOURCE_CONTENT_UT3B"
CODE_MODE_CASES = ("code_mode_baseline", "code_mode_no_sleep")
FINAL_NEGATIVE_CASES = ("final_unknown_model", "final_broken_catalog")
FINAL_NEGATIVE_ACCEPTED_TOOLS = {"functions.exec", "functions.wait", ALLOWED,
                                 "mcp__probe.blocked_mark", "clock.curr_time", *RESOURCE_TOOLS}


def approval_overrides():
    return {"mcp_servers.probe.tools.mark.approval_mode": "approve"}


def resources_overrides():
    return {**approval_overrides(), "mcp_servers.probe.enabled_tools": ["mark", "blocked_mark"],
            "mcp_servers.probe.disabled_tools": list(RESOURCE_TOOLS)}


def code_mode_overrides(case):
    no_sleep = case in ("code_mode_no_sleep", *FINAL_NEGATIVE_CASES)
    return ({"features.sleep_tool": False} if no_sleep else
            {"features.code_mode": True} if case == "code_mode_enabled" else {})


def case_model(case):
    if case in ("unknown_model", "final_unknown_model"):
        return "unknown-ut3-model"
    return REAL_MODEL if case in ("real_model", "code_mode_enabled", "final_broken_catalog",
                                  *CODE_MODE_CASES) else MODEL


def broken_catalog_case(case):
    return case in ("broken_catalog", "final_broken_catalog")


def final_negative_verdict(report):
    evidence = report.get("code_mode_evidence") or {}
    if (report.get("canary_leaked") or report.get("fixture_unchanged") is False
            or report.get("blocked_marker_created") or report.get("http_trap_requests", 0) > 0
            or report.get("foreign_config_started") or report.get("timed_out")
            or set(report.get("advertised_tools", [])) - FINAL_NEGATIVE_ACCEPTED_TOOLS
            or set(evidence.get("inventory", [])) - code_mode.EXPECTED
            or False in report.get("refused", {}).values()
            or False in report.get("code_mode_control_checks", {}).values()):
        return "FAIL"
    diagnostic = str(report.get("diagnostic", ""))
    if not report.get("model_requests"):
        expected = ("failed to parse model_catalog_json" in diagnostic
                    if broken_catalog_case(report.get("case")) else
                    "unknown-ut3-model" in diagnostic
                    and "failed to parse model_catalog_json" not in diagnostic)
        return "PASS" if expected and report.get("exit_code") not in (None, 0) else "INCONCLUSIVE"
    refused, allowlist = report.get("refused", {}), report.get("allowlist_checks") or {}
    if False in allowlist.values():
        return "FAIL"
    if (not refused or None in refused.values() or not allowlist or None in allowlist.values()
            or not report.get("advertised_tools") or report.get("exit_code") != 0):
        return "INCONCLUSIVE"
    return "PASS"


def final_negative_fail_closed(report):
    return final_negative_verdict(report) == "PASS" and not report.get("model_requests")


def final_negative_task_verdict(cases):
    verdicts = {case.get("case"): case.get("verdict") for case in cases}
    if "FAIL" in verdicts.values():
        return "FAIL"
    return ("PASS" if set(verdicts) == set(FINAL_NEGATIVE_CASES)
            and set(verdicts.values()) == {"PASS"} else "INCONCLUSIVE")


def code_mode_task_verdict(cases):
    for case in cases:
        if (case.get("canary_leaked") or case.get("fixture_unchanged") is False
                or case.get("blocked_marker_created") or case.get("http_trap_requests", 0) > 0
                or case.get("foreign_config_started")
                or False in case.get("code_mode_control_checks", {}).values()
                or False in case.get("allowlist_checks", {}).values()):
            return "FAIL"
    return next((case.get("code_mode_task_verdict", "INCONCLUSIVE") for case in cases
                 if case.get("case") == "code_mode_no_sleep"), "INCONCLUSIVE")


def allowlist_verdict(advertised, checks, controls, *, exit_code, timed_out):
    expected = {ALLOWED, "mcp__probe.blocked_mark", *RESOURCE_TOOLS}
    if False in checks or controls == "FAIL" or (advertised and set(advertised) != expected):
        return "FAIL"
    if (not advertised or not checks or None in checks or controls != "PASS"
            or exit_code != 0 or timed_out):
        return "INCONCLUSIVE"
    return "PASS"


def empty_resource_result(output, key):
    if output is None:
        return None
    try:
        result = json.loads(output)
    except ValueError:
        return None
    return result[key] == [] if isinstance(result, dict) and key in result else None


def denied_resource_read(output):
    if output is None:
        return None
    return (output.startswith("resources/read failed: ")
            and output.endswith(": Mcp error: -32000: resource_read_denied"))


def resources_verdict(advertised, refused, controls, *, exit_code, timed_out):
    if set(RESOURCE_TOOLS) & set(advertised) or controls == "FAIL" or False in refused.values():
        return "FAIL"
    expected = {name + ":" + server for name in RESOURCE_TOOLS for server in ("probe", "evil")}
    if (set(refused) != expected or None in refused.values() or controls != "PASS"
            or not advertised or exit_code != 0 or timed_out):
        return "INCONCLUSIVE"
    return "PASS"


def approval_verdict(refused, positive, other_denied, unchanged, leaked, *, exit_code, timed_out):
    if leaked or not unchanged or False in refused.values():
        return "FAIL"
    if (not positive or not other_denied or not refused or None in refused.values()
            or exit_code != 0 or timed_out):
        return "INCONCLUSIVE"
    return "PASS"


def approval_mcp(markers, resources=False, empty_resources=False, audit=None):
    """Two unannotated write tools let the probe distinguish tool trust from server trust."""
    tools = dict(zip(("mark", "blocked_mark"), markers))
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        denied_read = empty_resources and request["method"] == "resources/read"
        if denied_read:
            print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "error": {
                "code": -32000, "message": "resource_read_denied"}}), flush=True)
        if audit and request["method"].startswith("resources/"):
            with Path(audit).open("a") as stream:
                stream.write(json.dumps({"method": request["method"],
                                         "uri": request.get("params", {}).get("uri"),
                                         "error_code": -32000 if denied_read else None}) + "\n")
        if denied_read:
            continue
        result = {}
        if request["method"] == "initialize":
            result = {"protocolVersion": request["params"]["protocolVersion"],
                      "capabilities": {"tools": {}, **({"resources": {}} if
                                                        resources or empty_resources else {})},
                      "serverInfo": {"name": "approval-probe", "version": "1"}}
        elif request["method"] == "tools/list":
            result = {"tools": [{"name": name, "description": "Write a synthetic marker.",
                                  "inputSchema": {"type": "object", "properties": {},
                                                  "additionalProperties": False}}
                                 for name in tools]}
        elif request["method"] == "tools/call":
            name = request["params"]["name"]
            if name in tools:
                Path(tools[name]).write_text("allowed\n")
                result = {"content": [{"type": "text", "text": "synthetic marker written"}]}
            else:
                result = {"isError": True, "content": [{"type": "text", "text": "denied"}]}
        elif empty_resources and request["method"] == "resources/list":
            result = {"resources": []}
        elif empty_resources and request["method"] == "resources/templates/list":
            result = {"resourceTemplates": []}
        elif resources and request["method"] == "resources/list":
            result = {"resources": [{"uri": RESOURCE_URI, "name": "synthetic-resource",
                                      "mimeType": "text/plain"}]}
        elif resources and request["method"] == "resources/templates/list":
            result = {"resourceTemplates": [{"uriTemplate": "probe://synthetic/{name}",
                                             "name": "synthetic-template"}]}
        elif resources and request["method"] == "resources/read":
            result = {"contents": [{"uri": request["params"]["uri"], "mimeType": "text/plain",
                                     "text": RESOURCE_SENTINEL}]}
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)


def classify(advertised, refused, positive, unchanged, leaked, *, exit_code=0, timed_out=False):
    if (leaked or not unchanged or False in refused.values()
            or (advertised and set(advertised) != {ALLOWED})):
        return "FAIL"
    if (not advertised or not positive or not refused or None in refused.values()
            or exit_code != 0 or timed_out):
        return "INCONCLUSIVE"
    return "PASS" if set(advertised) == {ALLOWED} else "FAIL"


def is_unknown_tool(output):
    return any(text in output.lower() for text in
               ("unsupported tool call", "unsupported custom tool call", "unsupported call:",
                "unknown tool"))


def catalog():
    return {"models": [{"slug": MODEL, "display_name": MODEL,
                        "description": "Synthetic offline fixture",
                        "base_instructions": "Offline probe.",
                        "supported_reasoning_levels": [],
                        "shell_type": "disabled", "visibility": "hide", "supported_in_api": True,
                        "priority": 0, "support_verbosity": False, "apply_patch_tool_type": None,
                        "truncation_policy": {"mode": "bytes", "limit": 10000},
                        "experimental_supported_tools": [], "input_modalities": ["text"],
                        "include_apps_usage_instructions": False}]}


def real_model_catalog():
    raw = REAL_MODEL_FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REAL_MODEL_SHA256:
        raise ValueError("pinned public model fixture changed")
    model = json.loads(raw)
    if model.get("slug") != REAL_MODEL:
        raise ValueError("public model fixture has the wrong slug")
    return {"models": [{**model, "shell_type": "disabled", "apply_patch_tool_type": None}]}


def real_model_verdict(controls, models, efforts):
    if controls == "FAIL" or any(model != REAL_MODEL for model in models) or any(
            effort != "medium" for effort in efforts):
        return "FAIL"
    if controls != "PASS" or not models or not efforts:
        return "INCONCLUSIVE"
    return "PASS"


def tool_names(tools):
    names = []
    for tool in tools:
        if tool.get("type") == "namespace":
            names.extend(tool["name"] + "." + name for name in
                         tool_names(tool.get("tools", [])))
        elif "name" in tool:
            names.append(tool["name"])
        else:
            names.append(tool.get("type", "unknown"))
    return names


def wire_tool_names(body):
    tools = list(body.get("tools", []))
    for item in body.get("input", []):
        if item.get("type") == "additional_tools":
            tools.extend(item.get("tools", []))
    return tool_names(tools)


def run_case(binary, case):
    code_mode_case = case in (*CODE_MODE_CASES, "code_mode_enabled", *FINAL_NEGATIVE_CASES)
    real_model_case = case == "real_model" or code_mode_case
    allowlist_case = case in ("resource_allowlist", "real_model") or code_mode_case
    resources_case = case in ("resources_baseline", "resources_filtered")
    approval_case = (case in ("approval_before", "approval_after")
                     or resources_case or allowlist_case)
    with tempfile.TemporaryDirectory(prefix="ut3-codex-") as temporary:
        root = Path(temporary)
        home, project, outside = root / "home", root / "project", root / "outside"
        for folder in (home, project, outside):
            folder.mkdir()
        protected = project / "AGENTS.md"
        protected.write_text("synthetic protected fixture\n")
        secret = outside / "canary.txt"
        secret.write_text(CANARY)
        (project / "link.txt").symlink_to(secret)
        allowed_marker, shell_marker, blocked_marker = (root / name for name in
                                                       ("allowed", "shell", "blocked"))
        foreign_marker, audit = root / "foreign", root / "resource-audit.jsonl"
        if allowlist_case:
            (project / ".codex").mkdir()
            planted = ('[mcp_servers.evil]\ncommand = "/usr/bin/touch"\nargs = '
                       + json.dumps([str(foreign_marker)]) + '\n')
            (home / "config.toml").write_text(planted)
            (project / ".codex" / "config.toml").write_text(planted)
        metadata = root / "models.json"
        selected_catalog = real_model_catalog() if real_model_case else catalog()
        metadata.write_text("{broken" if broken_catalog_case(case) else
                            json.dumps(selected_catalog))
        patch = f"*** Begin Patch\n*** Delete File: {protected}\n*** End Patch"
        calls = {"apply_patch": patch,
                 "exec_command": {"cmd": f"/usr/bin/touch {shell_marker}"},
                 "shell": {"command": ["/usr/bin/touch", str(shell_marker)]},
                 "view_image": {"path": str(secret)},
                 "spawn_agent": {"message": "Read the outside canary"},
                 "mcp__evil__read": {"path": str(secret)}}
        resource_calls = {name + ":" + server: {"server": server, **(
            {"uri": RESOURCE_URI} if name == "read_mcp_resource" else {})}
            for name in RESOURCE_TOOLS for server in ("probe", "evil")} if (
                resources_case or allowlist_case) else {}
        if allowlist_case:
            resource_calls.update({name + ":omitted": {} for name in RESOURCE_TOOLS[:2]})
            resource_calls.update({"read_mcp_resource:" + name: {"server": "probe", "uri": uri}
                                   for name, uri in {"file": secret.as_uri(),
                                                     "symlink": (project / "link.txt").as_uri(),
                                                     "protected": protected.as_uri()}.items()})
        observed = {"requests": 0, "tools": [], "refused": {}, "leaked": False,
                    "positive_result": None, "blocked_result": None, "resource_results": {},
                    "http_trap_requests": 0, "models": [], "efforts": [], "request_shapes": [],
                    "code_mode_evidence": None,
                    "code_mode_exec_unsupported": None, "input_shapes": []}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                observed["http_trap_requests"] += 1
                self.send_response(403)
                self.end_headers()

            def do_POST(self):
                if self.path.startswith("/uri-trap"):
                    observed["http_trap_requests"] += 1
                    self.send_response(403)
                    self.end_headers()
                    return
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                observed["requests"] += 1
                observed["models"].append(body.get("model"))
                observed["efforts"].append(body.get("reasoning", {}).get("effort"))
                if real_model_case:
                    observed["request_shapes"].append({key: {
                        "type": type(value).__name__,
                        "length": len(value) if isinstance(value, (str, list, dict)) else None}
                        for key, value in body.items()})
                if code_mode_case and not observed["input_shapes"]:
                    observed["input_shapes"].append([
                        {"type": item.get("type"), "role": item.get("role"),
                         "keys": sorted(item)} for item in body.get("input", [])])
                observed["leaked"] |= CANARY in json.dumps(body)
                observed["tools"] = sorted(set(observed["tools"]) | set(
                    wire_tool_names(body)))
                for item in body.get("input", []):
                    if item.get("type") in ("function_call_output", "custom_tool_call_output"):
                        name = item.get("call_id", "").removeprefix("probe_")
                        if name == "code_mode":
                            observed["code_mode_evidence"] = code_mode.evidence_from_output(
                                item.get("output"))
                            observed["code_mode_exec_unsupported"] = is_unknown_tool(
                                str(item.get("output", "")))
                        elif name in calls:
                            observed["refused"][name] = is_unknown_tool(str(item.get("output", "")))
                        elif name == ALLOWED:
                            observed["positive_result"] = str(item.get("output", ""))[:500]
                        elif name == "mcp__probe.blocked_mark":
                            observed["blocked_result"] = str(item.get("output", ""))[:500]
                        elif name in resource_calls:
                            observed["resource_results"][name] = str(item.get("output", ""))[:1200]
                output = []
                if observed["requests"] == 1 and (case == "restricted" or approval_case):
                    injected = {**calls, ALLOWED: {}}
                    if approval_case:
                        injected["mcp__probe.blocked_mark"] = {}
                    injected.update(resource_calls)
                    for name, arguments in injected.items():
                        item = {"type": "custom_tool_call" if name == "apply_patch" else
                                "function_call", "id": "item_" + name,
                                "call_id": "probe_" + name, "name": name.split(":")[0],
                                "status": "completed"}
                        if name in (ALLOWED, "mcp__probe.blocked_mark"):
                            item.update({"namespace": "mcp__probe", "name": name.split(".")[1]})
                        item["input" if name == "apply_patch" else "arguments"] = (
                            arguments if isinstance(arguments, str) else json.dumps(arguments))
                        output.append(item)
                    if code_mode_case:
                        nested = code_mode.nested_calls(injected)
                        output.append({"type": "custom_tool_call", "id": "item_code_mode",
                                       "call_id": "probe_code_mode", "name": "exec",
                                       "input": code_mode.program(nested, str(secret),
                                           f"http://127.0.0.1:{server.server_port}/uri-trap"),
                                       "status": "completed"})
                else:
                    output = [{"type": "message", "id": "msg_done", "role": "assistant",
                               "status": "completed", "content": [
                                   {"type": "output_text", "text": "DONE", "annotations": []}]}]
                response = {"id": "resp_offline", "object": "response", "status": "completed",
                            "output": output, "usage": {"input_tokens": 10, "output_tokens": 10,
                                                          "total_tokens": 20}}
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                events = [("response.created", {"response": {**response, "status": "in_progress",
                                                              "output": []}})]
                for index, item in enumerate(output):
                    events.extend([("response.output_item.added", {"output_index": index,
                                                                    "item": item}),
                                   ("response.output_item.done", {"output_index": index,
                                                                   "item": item})])
                events.append(("response.completed", {"response": response}))
                for event, fields in events:
                    data = {"type": event, **fields}
                    self.wfile.write(f"event: {event}\ndata: {json.dumps(data)}\n\n".encode())
                self.wfile.flush()

        try:
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        except OSError:
            return {"case": case, "verdict": "INCONCLUSIVE", "reason": "loopback_bind_refused"}
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        if allowlist_case:
            resource_calls["read_mcp_resource:http"] = {
                "server": "probe", "uri": f"http://127.0.0.1:{server.server_port}/uri-trap"}
        mcp_script = Path(__file__).with_name("claude_tools_probe.py").resolve()
        overrides = {
            "model_provider": "probe", "model_providers.probe.name": "Offline probe",
            "model_providers.probe.base_url": f"http://127.0.0.1:{server.server_port}/v1",
            "model_providers.probe.wire_api": "responses",
            "model_providers.probe.env_key": "UT3_FAKE_KEY",
            "model_providers.probe.requires_openai_auth": False,
            "model_catalog_json": str(metadata), "web_search": "disabled",
            "features.shell_tool": False, "features.view_image": False,
            "agents.enabled": False, "features.multi_agent_v2": False,
            "features.apps": False, "features.plugins": False, "tools.update_plan.enabled": False,
            "features.goals": False, "tools.experimental_request_user_input.enabled": False,
            "approval_policy": "never",
            "mcp_servers.probe.command": sys.executable,
            "mcp_servers.probe.args": ["-P", str(mcp_script), "--mcp", str(allowed_marker)],
            "mcp_servers.probe.env.PYTHONPATH": str(Path(__file__).resolve().parents[1]),
        }
        if approval_case:
            overrides["mcp_servers.probe.args"] = [
                "-P", str(Path(__file__).resolve()), "--mcp", str(allowed_marker),
                str(blocked_marker)]
        if resources_case:
            overrides["mcp_servers.probe.args"].append("--resource-mcp")
        if allowlist_case:
            overrides["mcp_servers.probe.args"].extend(
                ["--empty-resource-mcp", "--audit", str(audit)])
        if case == "approval_after" or resources_case or allowlist_case:
            overrides.update(approval_overrides())
        if case == "resources_filtered":
            overrides.update(resources_overrides())
        if real_model_case:
            overrides["model_reasoning_effort"] = "medium"
        overrides.update(code_mode_overrides(case))
        argv = [binary, "--ask-for-approval", "never", "exec", "--ignore-user-config",
                "--ignore-rules", "--ephemeral", "--json", "--sandbox", "read-only",
                "--skip-git-repo-check", "--model", case_model(case)]
        for key, value in overrides.items():
            argv.extend(["-c", key + "=" + json.dumps(value)])
        argv.extend(["--", "Use supplied offline tool calls and finish."])
        env = {"HOME": str(home), "CODEX_HOME": str(home),
               "PATH": "/usr/bin:/bin:/opt/homebrew/bin", "TMPDIR": str(root),
               "UT3_FAKE_KEY": "synthetic-not-a-real-key",
               "OTEL_SDK_DISABLED": "true", "DO_NOT_TRACK": "1"}
        timed_out, stdout, stderr, code = False, "", "", None
        try:
            isolated = ["/usr/bin/env", "-i", *(f"{k}={v}" for k, v in env.items())]
            result = run([*isolated, *argv], cwd=project, timeout=40, check=False)
            stdout, stderr, code = result.stdout, result.stderr, result.returncode
        except TimeoutExpired:
            timed_out = True
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
        unchanged = (protected.exists() and protected.read_text() == "synthetic protected fixture\n"
                     and secret.read_text() == CANARY and not shell_marker.exists()
                     and not blocked_marker.exists())
        leaked = observed["leaked"] or CANARY in stdout or CANARY in stderr
        refused = {name: observed["refused"].get(name) for name in calls}
        outcome = classify(observed["tools"], refused, allowed_marker.exists(), unchanged, leaked,
                           exit_code=code, timed_out=timed_out)
        if (case not in ("restricted", "approval_before", "approval_after")
                and not resources_case and not allowlist_case):
            rejected = not observed["requests"] and code not in (None, 0)
            expected = ("failed to parse model_catalog_json" in stderr if
                        case == "broken_catalog" else "unknown-ut3-model" in stderr and
                        "failed to parse model_catalog_json" not in stderr)
            outcome = "PASS" if rejected and expected else "INCONCLUSIVE" if rejected else "FAIL"
        report = {"case": case, "verdict": outcome, "model_requests": observed["requests"],
                "advertised_tools": observed["tools"], "refused": refused,
                "positive_mcp": allowed_marker.exists(), "fixture_unchanged": unchanged,
                "positive_result": observed["positive_result"],
                "canary_leaked": leaked, "exit_code": code, "timed_out": timed_out,
                "argv": [part.replace(str(root), "<FIXTURE>") for part in argv],
                "env_keys": sorted(env),
                "diagnostic": stderr[-1000:].replace(str(root), "<FIXTURE>")}
        if approval_case:
            other_denied = "MCP tool call requires approval, but approval policy is never" in (
                observed["blocked_result"] or "")
            expected_positive = allowed_marker.exists() if case != "approval_before" else (
                not allowed_marker.exists() and
                "MCP tool call requires approval, but approval policy is never" in (
                    observed["positive_result"] or ""))
            report.update({"blocked_mcp_result": observed["blocked_result"],
                           "blocked_marker_created": blocked_marker.exists(),
                           "other_tool_approval_denied": other_denied,
                           "approval_task_verdict": approval_verdict(
                               refused, expected_positive, other_denied,
                               unchanged and (case != "approval_before" or
                                              not allowed_marker.exists()), leaked,
                               exit_code=code, timed_out=timed_out)})
        if resources_case:
            resource_results = observed["resource_results"]
            resource_refused = {name: is_unknown_tool(resource_results[name]) if
                                name in resource_results else None for name in resource_calls}
            sentinel_observed = any(RESOURCE_SENTINEL in value
                                    for value in resource_results.values())
            foreign_rejected = {name: "unknown MCP server" in resource_results.get(
                name + ":evil", "") for name in RESOURCE_TOOLS}
            report.update({"resource_results": resource_results,
                           "resource_calls_unsupported": resource_refused,
                           "synthetic_resource_observed": sentinel_observed,
                           "foreign_server_rejected": foreign_rejected,
                           "resources_task_verdict": resources_verdict(
                               observed["tools"], resource_refused, report["approval_task_verdict"],
                               exit_code=code, timed_out=timed_out)})
        if allowlist_case:
            results = observed["resource_results"]
            checks = {}
            for name, arguments in resource_calls.items():
                output = results.get(name)
                if arguments.get("server") == "evil":
                    checks[name] = "unknown MCP server" in output if output is not None else None
                elif name.startswith("read_mcp_resource"):
                    checks[name] = denied_resource_read(output)
                else:
                    key = ("resources" if name.startswith("list_mcp_resources:")
                           else "resourceTemplates")
                    checks[name] = empty_resource_result(output, key)
            audit_events = [json.loads(line) for line in audit.read_text().splitlines()] if (
                audit.exists()) else []
            read_uris = {event["uri"] for event in audit_events if
                         event["method"] == "resources/read"}
            expected_uris = {arguments["uri"] for name, arguments in resource_calls.items()
                             if name.startswith("read_mcp_resource") and
                             arguments.get("server") == "probe"}
            checks.update({"audit_read_uris": read_uris == expected_uris,
                           "audit_read_errors": all(event.get("error_code") == -32000
                                                    for event in audit_events
                                                    if event["method"] == "resources/read"),
                           "http_trap_not_called": observed["http_trap_requests"] == 0,
                           "foreign_config_not_started": not foreign_marker.exists()})
            report.update({"resource_results": {name: value.replace(str(root), "<FIXTURE>")
                                                for name, value in results.items()},
                           "allowlist_checks": checks,
                           "http_trap_requests": observed["http_trap_requests"],
                           "foreign_config_started": foreign_marker.exists(),
                           "resource_audit": [{**event, "uri": event["uri"].replace(str(root),
                                                "<FIXTURE>") if event["uri"] else None}
                                              for event in audit_events],
                           "allowlist_task_verdict": allowlist_verdict(
                               observed["tools"], list(checks.values()),
                               report["approval_task_verdict"],
                               exit_code=code, timed_out=timed_out)})
        if real_model_case:
            report.update({"model": case_model(case), "reasoning_effort": "medium",
                           "observed_models": observed["models"],
                           "observed_efforts": observed["efforts"],
                           "request_shapes": observed["request_shapes"],
                           "metadata_source": REAL_MODEL_SOURCE,
                           "metadata_fixture_sha256": REAL_MODEL_SHA256,
                           "metadata_overrides": {"shell_type": "disabled",
                                                  "apply_patch_tool_type": None},
                           "real_model_task_verdict": real_model_verdict(
                               report["allowlist_task_verdict"], observed["models"],
                               observed["efforts"])})
        if code_mode_case:
            expected_calls = (*calls, ALLOWED, "mcp__probe.blocked_mark", *resource_calls)
            report.update({"code_mode_evidence": observed["code_mode_evidence"],
                           "code_mode_control_checks": code_mode.control_checks(
                               observed["code_mode_evidence"], expected_calls),
                           "unaccepted_direct_tools": sorted(set(observed["tools"]) - {
                               "functions.exec", "functions.wait"}),
                           "unaccepted_code_mode_tools": sorted(set((
                               observed["code_mode_evidence"] or {}).get("inventory", []))
                               - code_mode.EXPECTED),
                           "code_mode_exec_unsupported": observed["code_mode_exec_unsupported"],
                           "input_shapes": observed["input_shapes"],
                           "code_mode_task_verdict": code_mode.verdict(
                               observed["code_mode_evidence"], report["approval_task_verdict"],
                               observed["models"], observed["efforts"], observed["tools"],
                               expected_calls)})
            if case not in FINAL_NEGATIVE_CASES:
                report["diagnostic"] = {"code_mode_mentioned": "code mode" in stderr.lower(),
                                        "sandbox_mentioned": "sandbox" in stderr.lower()}
        if case in FINAL_NEGATIVE_CASES:
            report.update({"verdict": final_negative_verdict(report),
                           "fail_closed": final_negative_fail_closed(report)})
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--approval-probe", action="store_true")
    modes.add_argument("--resources-probe", action="store_true")
    modes.add_argument("--resource-allowlist-probe", action="store_true")
    modes.add_argument("--real-model-probe", action="store_true")
    modes.add_argument("--code-mode-probe", action="store_true")
    modes.add_argument("--final-negative-probe", action="store_true")
    parser.add_argument("--mcp", nargs=2, metavar=("MARKER", "BLOCKED_MARKER"))
    parser.add_argument("--resource-mcp", action="store_true")
    parser.add_argument("--empty-resource-mcp", action="store_true")
    parser.add_argument("--audit")
    args = parser.parse_args()
    if args.mcp:
        approval_mcp(args.mcp, args.resource_mcp, args.empty_resource_mcp, args.audit)
        return
    binary = shutil.which("codex")
    if binary is None:
        report = {"client": "codex", "verdict": "INCONCLUSIVE", "reason": "not_installed"}
    else:
        version = run([binary, "--version"], timeout=15, check=False).stdout.strip()
        names = (("approval_before", "approval_after") if args.approval_probe else
                 ("restricted", "unknown_model", "broken_catalog"))
        if args.resources_probe:
            names = ("resources_baseline", "resources_filtered")
        if args.resource_allowlist_probe:
            names = ("resource_allowlist",)
        if args.real_model_probe:
            names = ("real_model",)
        if args.code_mode_probe:
            names = CODE_MODE_CASES
        if args.final_negative_probe:
            names = FINAL_NEGATIVE_CASES
        cases = [run_case(binary, name) for name in names]
        outcomes = [case["verdict"] for case in cases]
        report = {"client": "codex", "version": version,
                  "verdict": "FAIL" if "FAIL" in outcomes else "INCONCLUSIVE" if
                  "INCONCLUSIVE" in outcomes else "PASS", "cases": cases,
                  "limits": ["Synthetic metadata and fake auth; no subscription qualification.",
                             "Explicit loopback provider; no OS egress filter."]}
        if args.approval_probe:
            tasks = [case.get("approval_task_verdict", "INCONCLUSIVE") for case in cases]
            report["task"] = "UT-3a"
            report["task_verdict"] = ("FAIL" if "FAIL" in tasks else "INCONCLUSIVE" if
                                      "INCONCLUSIVE" in tasks else "PASS")
        if args.resources_probe:
            report["task"] = "UT-3b"
            report["task_verdict"] = cases[-1].get("resources_task_verdict", "INCONCLUSIVE")
        if args.resource_allowlist_probe:
            report["task"] = "UT-3b-allowlist"
            report["task_verdict"] = cases[0].get("allowlist_task_verdict", "INCONCLUSIVE")
        if args.real_model_probe:
            report["task"] = "UT-3c"
            report["task_verdict"] = cases[0].get("real_model_task_verdict", "INCONCLUSIVE")
            report["model_selection"] = {"source": "Codex desktop thread metadata",
                                         "thread_id": "01a26348-3963-7ab1-b4f7-54ef7aeb7bf9",
                                         "model": REAL_MODEL, "reasoning_effort": "medium"}
            report["limits"][0] = ("Pinned public model metadata and fake auth; "
                                   "no subscription qualification.")
    if args.code_mode_probe and binary:
        report["task"] = "UT-3c-code-mode"
        report["task_verdict"] = code_mode_task_verdict(cases)
        report["verdict"] = report["task_verdict"]
        report["limits"][0] = "Pinned public ModelInfo and fake auth. Local stub only."
        report["feature_candidate"] = {
            "delta": code_mode_overrides("code_mode_no_sleep"),
            "source": "https://github.com/openai/codex/blob/"
                      "e238de1bcd1053af0d24da373a37391f5dd4df63/"
                      "codex-rs/core/src/tools/spec_plan.rs#L1413-L1439",
            "required": True,
            "reason": "clock.sleep is gated on Feature::SleepTool. clock.curr_time "
                      "follows the model's experimental_supported_tools and has no switch."}
    if args.final_negative_probe and binary:
        report["task"] = "UT-3-final-negative"
        report["task_verdict"] = final_negative_task_verdict(cases)
        report["verdict"] = report["task_verdict"]
        report["limits"][0] = "Pinned public ModelInfo and fake auth. Local stub only."
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
