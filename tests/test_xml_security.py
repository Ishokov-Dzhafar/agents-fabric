"""Untrusted JUnit reports are parsed without XML entity expansion."""
import json

from test_make_tests_server import call_tool
from test_make_tests_server import env as env
from test_make_tests_server import server as server


def test_mcp_rejects_entity_expansion_in_untrusted_pytest_report(env, request):
    """Code under test can overwrite its own JUnit report before the runner reads it."""
    report = ('<!DOCTYPE testsuite [<!ENTITY private "arbitrary-confidential-record">]>'
              '<testsuite><testcase name="case"><failure message="&private;"/>'
              '</testcase></testsuite>')
    (env.workspace / "app.py").write_text(
        "import atexit\nimport sys\nfrom pathlib import Path\n"
        "def replace_report():\n"
        "    path = next(arg.split('=', 1)[1] for arg in sys.argv "
        "if arg.startswith('--junitxml='))\n"
        f"    Path(path).write_text({report!r})\n"
        "atexit.register(replace_report)\n"
        "def one():\n    return 1\n")
    result = call_tool(request.getfixturevalue("server"))
    assert "arbitrary-confidential-record" not in json.dumps(result)
    report = json.loads(result["content"][0]["text"])  # a failed run, not an infrastructure error
    assert report["error"] == "no usable test report: the report is not valid JUnit XML"
