from pocketflow import Node, Flow


class Decide(Node):
    def prep(self, shared):
        return shared["score"]

    def post(self, shared, prep_res, exec_res):
        shared["trace"].append("decide")
        return "pass" if prep_res >= 60 else "fail"


class Finish(Node):
    def __init__(self, label):
        super().__init__()
        self.label = label

    def post(self, shared, prep_res, exec_res):
        shared["trace"].append(self.label)
        return "default"


if __name__ == "__main__":
    decide = Decide()
    passed = Finish("passed")
    failed = Finish("failed")
    decide - "pass" >> passed
    decide - "fail" >> failed
    flow = Flow(start=decide)
    shared = {"score": 82, "trace": []}
    assert flow.run(shared) == "default"
    assert shared["trace"] == ["decide", "passed"]
    print(shared)
