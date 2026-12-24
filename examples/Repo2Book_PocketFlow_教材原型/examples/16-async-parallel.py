import asyncio
from pocketflow import AsyncParallelBatchNode, AsyncFlow


class Fetch(AsyncParallelBatchNode):
    async def prep_async(self, shared):
        return shared["items"]

    async def exec_async(self, item):
        await asyncio.sleep(0.01)
        return item * 10

    async def post_async(self, shared, prep_res, exec_res):
        shared["results"] = exec_res
        return "default"


async def main():
    shared = {"items": [3, 1, 2]}
    await AsyncFlow(start=Fetch()).run_async(shared)
    assert shared["results"] == [30, 10, 20]
    print(shared)


if __name__ == "__main__":
    asyncio.run(main())
