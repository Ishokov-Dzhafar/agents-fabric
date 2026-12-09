"""A scripted LLMAdapter for tests: replaces the model seam, makes no network call."""


class FakeLLMAdapter:
    """Answers each `complete` call with the next scripted item: an LLMResponse is returned and
    an exception is raised. Every request is recorded; an exhausted script is a test error."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []

    def complete(self, messages, response_schema, tools, timeout):
        self.requests.append({"messages": list(messages), "response_schema": response_schema,
                              "tools": tools, "timeout": timeout})
        if not self.script:
            raise AssertionError("the FakeLLMAdapter script is exhausted")
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item
