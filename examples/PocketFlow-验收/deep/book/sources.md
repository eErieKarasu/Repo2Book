# 源码索引

每段都来自本书固定的源码快照。行号含首尾两行，点击知识点返回相关讲解。

`f74d023f93607b8c3268133339a5e532a949898c`

<a id="src-node-E1"></a>

## pocketflow/\_\_init\_\_.py · L9–16

返回　[节点协议 / 01](01.md#point-node-1)　·　[节点协议 / 02](01.md#point-node-2)

~~~py
    def prep(self,shared): pass
    def exec(self,prep_res): pass
    def post(self,shared,prep_res,exec_res): pass
    def _exec(self,prep_res): return self.exec(prep_res)
    def _run(self,shared): p=self.prep(shared); e=self._exec(p); return self.post(shared,p,e)
    def run(self,shared): 
        if self.successors: warnings.warn("Node won't run successors. Use Flow.")  
        return self._run(shared)
~~~

<a id="src-node-E2"></a>

## pocketflow/\_\_init\_\_.py · L26–34

返回　[节点协议 / 02](01.md#point-node-2)

~~~py
class Node(BaseNode):
    def __init__(self,max_retries=1,wait=0): super().__init__(); self.max_retries,self.wait=max_retries,wait
    def exec_fallback(self,prep_res,exc): raise exc
    def _exec(self,prep_res):
        for self.cur_retry in range(self.max_retries):
            try: return self.exec(prep_res)
            except Exception as e:
                if self.cur_retry==self.max_retries-1: return self.exec_fallback(prep_res,e)
                if self.wait>0: time.sleep(self.wait)
~~~

<a id="src-flow-E2"></a>

## pocketflow/\_\_init\_\_.py · L6–8

返回　[分支调度 / 01](02.md#point-flow-1)

~~~py
    def next(self,node,action="default"):
        if action in self.successors: warnings.warn(f"Overwriting successor for action '{action}'")
        self.successors[action]=node; return node
~~~

<a id="src-flow-E3"></a>

## pocketflow/\_\_init\_\_.py · L17–24

返回　[分支调度 / 01](02.md#point-flow-1)

~~~py
    def __rshift__(self,other): return self.next(other)
    def __sub__(self,action):
        if isinstance(action,str): return _ConditionalTransition(self,action)
        raise TypeError("Action must be a string")

class _ConditionalTransition:
    def __init__(self,src,action): self.src,self.action=src,action
    def __rshift__(self,tgt): return self.src.next(tgt,self.action)
~~~

<a id="src-flow-E4"></a>

## pocketflow/\_\_init\_\_.py · L39–45

返回　[分支调度 / 01](02.md#point-flow-1)　·　[分支调度 / 03](02.md#point-flow-3)　·　[分支调度 / 04](02.md#point-flow-4)

~~~py
class Flow(BaseNode):
    def __init__(self,start=None): super().__init__(); self.start_node=start
    def start(self,start): self.start_node=start; return start
    def get_next_node(self,curr,action):
        nxt=curr.successors.get(action or "default")
        if not nxt and curr.successors: warnings.warn(f"Flow ends: '{action}' not found in {list(curr.successors)}")
        return nxt
~~~

<a id="src-flow-E1"></a>

## pocketflow/\_\_init\_\_.py · L12–16

返回　[分支调度 / 02](02.md#point-flow-2)　·　[分支调度 / 03](02.md#point-flow-3)

~~~py
    def _exec(self,prep_res): return self.exec(prep_res)
    def _run(self,shared): p=self.prep(shared); e=self._exec(p); return self.post(shared,p,e)
    def run(self,shared): 
        if self.successors: warnings.warn("Node won't run successors. Use Flow.")  
        return self._run(shared)
~~~

<a id="src-flow-E5"></a>

## pocketflow/\_\_init\_\_.py · L46–51

返回　[分支调度 / 02](02.md#point-flow-2)　·　[分支调度 / 03](02.md#point-flow-3)　·　[分支调度 / 04](02.md#point-flow-4)

~~~py
    def _orch(self,shared,params=None):
        curr,p,last_action =copy.copy(self.start_node),(params or {**self.params}),None
        while curr: curr.set_params(p); last_action=curr._run(shared); curr=copy.copy(self.get_next_node(curr,last_action))
        return last_action
    def _run(self,shared): p=self.prep(shared); o=self._orch(shared); return self.post(shared,p,o)
    def post(self,shared,prep_res,exec_res): return exec_res
~~~

<a id="src-batch-E1"></a>

## pocketflow/\_\_init\_\_.py · L36–37

返回　[批处理 / 01](03.md#point-batch-1)　·　[批处理 / 02](03.md#point-batch-2)

~~~py
class BatchNode(Node):
    def _exec(self,items): return [super(BatchNode,self)._exec(i) for i in (items or [])]
~~~

<a id="src-batch-E3"></a>

## pocketflow/\_\_init\_\_.py · L9–16

返回　[批处理 / 01](03.md#point-batch-1)　·　[批处理 / 02](03.md#point-batch-2)

~~~py
    def prep(self,shared): pass
    def exec(self,prep_res): pass
    def post(self,shared,prep_res,exec_res): pass
    def _exec(self,prep_res): return self.exec(prep_res)
    def _run(self,shared): p=self.prep(shared); e=self._exec(p); return self.post(shared,p,e)
    def run(self,shared): 
        if self.successors: warnings.warn("Node won't run successors. Use Flow.")  
        return self._run(shared)
~~~

<a id="src-batch-E2"></a>

## pocketflow/\_\_init\_\_.py · L26–34

返回　[批处理 / 02](03.md#point-batch-2)

~~~py
class Node(BaseNode):
    def __init__(self,max_retries=1,wait=0): super().__init__(); self.max_retries,self.wait=max_retries,wait
    def exec_fallback(self,prep_res,exc): raise exc
    def _exec(self,prep_res):
        for self.cur_retry in range(self.max_retries):
            try: return self.exec(prep_res)
            except Exception as e:
                if self.cur_retry==self.max_retries-1: return self.exec_fallback(prep_res,e)
                if self.wait>0: time.sleep(self.wait)
~~~

[返回学习指南](index.md)
