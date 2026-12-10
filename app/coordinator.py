class CoordinatorAgent:
    """Deterministic router: intentionally does not invoke an LLM."""
    def __init__(self, finder, explainer):
        self.finder, self.explainer = finder, explainer

    def route(self, operation: str):
        if operation == "detect":
            return self.finder
        if operation == "explain":
            return self.explainer
        raise ValueError(f"Unsupported operation: {operation}")
