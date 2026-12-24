from pocketflow import Node


class Double(Node):
    def prep(self, shared):
        return shared["number"]

    def exec(self, value):
        return value * 2

    def post(self, shared, prep_res, exec_res):
        shared["result"] = exec_res
        return "done"


if __name__ == "__main__":
    shared = {"number": 7}
    assert Double().run(shared) == "done"
    assert shared["result"] == 14
    print(shared)
