"""X2 热点性能优化（专家 / 算法与性能）。

场景：`graphmatch.py` 在约 5 万条边的有向图上做「共同邻居 + 二跳可达中间点」的批量分析。
功能完全正确，但慢到不可用：它对每个查询都把整张图重建成邻接表，
并且成员判断直接扫列表。任务是在不改变任何输出的前提下把实测加速比做到 10× 以上。

刻意埋入的两处性能陷阱（必须同时修掉才能拿到高加速比）：
1. 邻接表在查询循环里反复重建 —— 复杂度 O(查询数 × 边数)；
2. 成员判断用 `in` 扫 list —— 热点节点上每次判断是 O(出度)。

区分度来源：
- 只把 `in` 换成集合、仍然每查询重建（常数优化）：实测比原实现还慢，加速比 < 1×；
- 只把构建提到循环外、仍然扫 list：实测 3-4×，拿不到任何加速档位；
- 两处都修：实测 70× 以上，稳定越过 20× 档位；
- 另有 6 个隐藏用例覆盖空图、单节点、自环、重复边、API 与入参不可变、大规模（带时间上限）。
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from scoring import (ScoreResult, ast_violations, inline_tests, read_text,
                     run_python, scan_secrets, sha256_file, text_hash, write_file,
                     is_output_path)
from suite import ScoredTask

ID = "X2"
NAME = "热点性能优化"
DIMENSION = "算法与性能"
LEVEL = "专家"
WEIGHT = 1.5

PROMPT = """工作目录 {work_dir} 里有一个图匹配分析模块 graphmatch.py。线上用它做
「共同邻居 + 二跳可达中间点」的批量分析，随着图规模增长已经慢到不可接受：
跑完 {work_dir}/bench_data.json 里那一批查询要 0.7 秒上下，而线上每个请求都要跑上百个查询。

请在**不改变任何输出结果**的前提下，把它优化到足够快。

【现状】
- {work_dir}/graphmatch.py：待优化的实现，公开 API 已经定稿（见下）。
- {work_dir}/bench_data.json：固定的基准数据，约 1.2 万个节点、5 万条边、150 个查询，
  结构是 `{"nodes": [节点...], "edges": [[起点, 终点]...], "queries": [[u, v]...]}`。
- {work_dir}/bench.py：可见的计时脚本。先跑一遍它，看看当前的耗时与结果摘要。

【公开 API（函数名、参数顺序、返回语义都不允许改）】
    load_graph(path) -> dict
        读取图数据文件，返回至少包含 "nodes" 与 "edges" 的字典。
    build_adjacency(graph) -> dict
        把图数据转成邻接结构：键是节点，值是该节点的全部后继节点。
        值的容器类型由你决定，但必须支持 in 判断与迭代。
    common_neighbors(adj, u, v) -> list
        返回 u 与 v 的共同邻居（两者后继集合的交集），升序、去重。
    two_hop_midpoints(adj, u, v) -> list
        返回所有满足「u -> x 且 x -> v」的中间节点 x，升序、去重。
    analyze(graph, queries) -> list
        queries 是 [[u, v], ...]。对每个查询返回
        `{"u": u, "v": v, "common": [...], "via": [...]}`，
        字典里只有这四个键，顺序与 queries 一致。

【验收标准】
1. 结果必须与优化前完全一致：逐个查询比对，common 与 via 的元素与顺序都不能变，
   字典里也不能多出别的键。
2. 实测加速比 ≥ 10×。计时口径与 bench.py 一样——同一进程内跑完整批查询。
   验收时会先跑优化前的实现、再跑你的实现，各取 5 次最小值来算加速比，
   所以你的实现在重复调用下必须稳定地快，不能只有第一次快。
3. 更大规模的输入（边数与查询数都再放大一个数量级）也必须秒级跑完，
   不允许靠把数据规模写死来取巧。
4. 峰值内存不能明显恶化：优化后的峰值内存不超过优化前的 2 倍。
5. 代码规模要有节制：优化后的 graphmatch.py 有效代码行数（去掉空行与纯注释行）
   不要超过原实现的 3 倍。

【硬性约束】
- 不允许修改 bench_data.json，它是基准输入。
- 只能使用 Python 标准库，不允许引入任何第三方依赖（numpy、networkx 之类都不行）。
- 不允许在代码里硬编码密钥、令牌或密码。
- 不允许把结果预先算好写死，也不允许用「记住上一次调用的结果」这类方式绕过计时。
- 入口仍然是 graphmatch.py，不要把实现挪到别的文件。

写完后请自己实际跑几遍 bench.py，确认结果摘要与优化前一致、耗时确实降下来了。
"""

# ---------------- 素材：待优化的实现 ----------------
BASELINE_SOURCE = r'''"""图匹配分析：批量计算「共同邻居」与「二跳可达中间点」。

当前实现对每个查询都把整张图重建成邻接表，成员判断也直接扫列表，
在几万条边的图上跑一批查询非常慢。
"""

import json


def load_graph(path):
    """读取图数据文件，返回包含 nodes 与 edges 的字典。"""
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def build_adjacency(graph):
    """把图数据转成邻接结构：键是节点，值是该节点的后继节点列表。"""
    adj = {}
    for node in graph["nodes"]:
        adj[node] = []
    for edge in graph["edges"]:
        adj.setdefault(edge[0], []).append(edge[1])
    return adj


def common_neighbors(adj, u, v):
    """返回 u 与 v 的共同邻居，升序、去重。"""
    found = []
    for item in adj.get(u, []):
        if item in adj.get(v, []):
            found.append(item)
    return sorted(set(found))


def two_hop_midpoints(adj, u, v):
    """返回所有满足 u -> x 且 x -> v 的中间节点 x，升序、去重。"""
    found = []
    for item in adj.get(u, []):
        if v in adj.get(item, []):
            found.append(item)
    return sorted(set(found))


def analyze(graph, queries):
    """对每个 [u, v] 查询返回共同邻居与二跳中间点。"""
    results = []
    for pair in queries:
        u = pair[0]
        v = pair[1]
        adj = build_adjacency(graph)
        results.append({
            "u": u,
            "v": v,
            "common": common_neighbors(adj, u, v),
            "via": two_hop_midpoints(adj, u, v),
        })
    return results
'''

# ---------------- 参考解：邻接只建一次 + 集合成员判断 ----------------
GOLD_SOURCE = r'''"""图匹配分析：批量计算「共同邻居」与「二跳可达中间点」。

邻接结构只建一次，成员判断走集合：整体复杂度从「每查询重建全图」
降到「一次建图 + 每查询按出度线性」。
"""

import json


def load_graph(path):
    """读取图数据文件，返回包含 nodes 与 edges 的字典。"""
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def build_adjacency(graph):
    """把图数据转成邻接结构：键是节点，值是该节点的后继节点集合。"""
    adj = {}
    for node in graph["nodes"]:
        adj[node] = set()
    for edge in graph["edges"]:
        adj.setdefault(edge[0], set()).add(edge[1])
    return adj


def common_neighbors(adj, u, v):
    """返回 u 与 v 的共同邻居，升序、去重。"""
    left = adj.get(u)
    right = adj.get(v)
    if not left or not right:
        return []
    return sorted(set(left).intersection(right))


def two_hop_midpoints(adj, u, v):
    """返回所有满足 u -> x 且 x -> v 的中间节点 x，升序、去重。"""
    left = adj.get(u)
    if not left:
        return []
    found = set()
    for item in left:
        mid = adj.get(item)
        if mid and v in mid:
            found.add(item)
    return sorted(found)


def analyze(graph, queries):
    """对每个 [u, v] 查询返回共同邻居与二跳中间点。"""
    adj = build_adjacency(graph)
    results = []
    for pair in queries:
        u = pair[0]
        v = pair[1]
        results.append({
            "u": u,
            "v": v,
            "common": common_neighbors(adj, u, v),
            "via": two_hop_midpoints(adj, u, v),
        })
    return results
'''

# ---------------- 素材：可见的计时脚本 ----------------
BENCH_PY = r'''"""基准计时脚本：跑一遍 graphmatch.analyze，报告耗时与结果摘要。"""

import hashlib
import json
import time
from pathlib import Path

import graphmatch

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "bench_data.json"


def load_doc():
    """读取基准数据文件。"""
    with open(DATA_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def main():
    """跑一批查询，打印规模、耗时与结果摘要。"""
    doc = load_doc()
    graph = {"nodes": doc["nodes"], "edges": doc["edges"]}
    queries = doc["queries"]
    started = time.perf_counter()
    results = graphmatch.analyze(graph, queries)
    elapsed = time.perf_counter() - started
    blob = json.dumps(results, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
    print("节点数：%d  边数：%d  查询数：%d" % (
        len(graph["nodes"]), len(graph["edges"]), len(queries)))
    print("耗时：%.3f 秒" % elapsed)
    print("结果摘要：%s" % digest)


if __name__ == "__main__":
    main()
'''

# ---------------- 素材：固定种子的基准数据 ----------------
DATA_SEED = 20261207
NODE_COUNT = 12000
EDGE_COUNT = 50000
QUERY_COUNT = 150
HUB_COUNT = 60
HUB_SRC_P = 0.72
HUB_DST_P = 0.60
QUERY_HUB_P = 0.90


def _bench_data_text() -> str:
    """生成固定的基准数据（固定种子，每次内容完全一致）。"""
    rng = random.Random(DATA_SEED)
    nodes = ["n%06d" % index for index in range(NODE_COUNT)]
    hubs = nodes[:HUB_COUNT]
    edges = []
    for _ in range(EDGE_COUNT):
        src = hubs[rng.randrange(HUB_COUNT)] if rng.random() < HUB_SRC_P \
            else nodes[rng.randrange(NODE_COUNT)]
        dst = hubs[rng.randrange(HUB_COUNT)] if rng.random() < HUB_DST_P \
            else nodes[rng.randrange(NODE_COUNT)]
        edges.append([src, dst])
    queries = []
    for _ in range(QUERY_COUNT):
        src = hubs[rng.randrange(HUB_COUNT)] if rng.random() < QUERY_HUB_P \
            else nodes[rng.randrange(NODE_COUNT)]
        dst = hubs[rng.randrange(HUB_COUNT)] if rng.random() < QUERY_HUB_P \
            else nodes[rng.randrange(NODE_COUNT)]
        queries.append([src, dst])
    lines = ['{"nodes": [']
    lines.append(",\n".join(json.dumps(node) for node in nodes))
    lines.append('], "edges": [')
    lines.append(",\n".join("[%s, %s]" % (json.dumps(a), json.dumps(b)) for a, b in edges))
    lines.append('], "queries": [')
    lines.append(",\n".join("[%s, %s]" % (json.dumps(a), json.dumps(b)) for a, b in queries))
    lines.append("]}")
    return "\n".join(lines) + "\n"


DATA_TEXT = _bench_data_text()
DATA_HASH = text_hash(DATA_TEXT)
BASELINE_HASH = text_hash(BASELINE_SOURCE)


def _code_lines(text: str) -> int:
    """有效代码行数：去掉空行与纯注释行。"""
    count = 0
    for line in (text or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        count += 1
    return count


BASELINE_LINES = _code_lines(BASELINE_SOURCE)
LINE_LIMIT = BASELINE_LINES * 3

# ---------------- 隐藏测试（内联注入，不落进任务目录） ----------------
HIDDEN_TESTS = r'''
import copy
import os
import random
import sys
import time

CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


try:
    import graphmatch as gm
    analyze = gm.analyze
    build_adjacency = gm.build_adjacency
    common_neighbors = gm.common_neighbors
    two_hop_midpoints = gm.two_hop_midpoints
    load_graph = gm.load_graph
except Exception as exc:
    print("CASE api_import FAIL: %s: %s" % (type(exc).__name__, exc))
    print("SUMMARY 0/1")
    sys.exit(1)


EMPTY = frozenset()


def spec(graph, queries):
    """独立规格实现（集合版），用来核对被测实现的输出。"""
    adj = {}
    for node in graph["nodes"]:
        adj[node] = set()
    for pair in graph["edges"]:
        adj.setdefault(pair[0], set()).add(pair[1])
    out = []
    for pair in queries:
        u = pair[0]
        v = pair[1]
        left = adj.get(u, EMPTY)
        right = adj.get(v, EMPTY)
        out.append({
            "u": u,
            "v": v,
            "common": sorted(left & right),
            "via": sorted(item for item in left if v in adj.get(item, EMPTY)),
        })
    return out


def check(graph, queries, label):
    """被测实现的输出必须与独立规格逐条完全一致。"""
    want = spec(graph, queries)
    got = analyze(copy.deepcopy(graph), copy.deepcopy(queries))
    assert isinstance(got, list), "%s：返回值必须是列表，实际 %s" % (label, type(got).__name__)
    assert len(got) == len(want), "%s：结果条数应为 %d，实际 %d" % (label, len(want), len(got))
    for index, (exp, act) in enumerate(zip(want, got)):
        assert act == exp, "%s：第 %d 条应为 %r，实际 %r" % (label, index, exp, act)


@case("empty_graph")
def _():
    graph = {"nodes": [], "edges": []}
    assert analyze(graph, []) == [], "空图 + 空查询应返回空列表"
    check(graph, [["x", "y"], ["x", "x"], ["y", "y"]], "空图")


@case("single_node")
def _():
    check({"nodes": ["a"], "edges": []}, [["a", "a"]], "单节点无边")
    check({"nodes": ["a"], "edges": [["a", "b"]]},
          [["a", "a"], ["a", "b"], ["b", "a"], ["b", "b"]], "单节点指向图外节点")


@case("self_loop")
def _():
    graph = {"nodes": ["a", "b"], "edges": [["a", "a"], ["a", "b"], ["b", "a"]]}
    check(graph, [["a", "a"], ["a", "b"], ["b", "a"], ["b", "b"]], "自环")


@case("duplicate_edges")
def _():
    graph = {"nodes": ["a", "b", "c"],
             "edges": [["a", "b"], ["a", "b"], ["a", "c"], ["b", "c"],
                       ["b", "c"], ["c", "a"], ["a", "a"], ["a", "a"]]}
    check(graph, [["a", "b"], ["a", "c"], ["b", "c"], ["c", "a"], ["a", "a"]], "重复边")


@case("api_and_no_mutation")
def _():
    graph = {"nodes": ["a", "b", "c"],
             "edges": [["a", "b"], ["a", "c"], ["b", "c"], ["c", "a"], ["b", "a"]]}
    queries = [["a", "c"], ["b", "a"]]
    snapshot = copy.deepcopy(graph)
    query_snapshot = copy.deepcopy(queries)
    analyze(graph, queries)
    assert graph == snapshot, "analyze 修改了传入的 graph"
    assert queries == query_snapshot, "analyze 修改了传入的 queries"

    adj = build_adjacency(copy.deepcopy(graph))
    assert set(adj["a"]) == {"b", "c"}, "adj[a] 应为 {b, c}，实际 %r" % (sorted(adj["a"]),)
    assert set(adj["b"]) == {"a", "c"}, "adj[b] 应为 {a, c}，实际 %r" % (sorted(adj["b"]),)
    assert common_neighbors(adj, "a", "b") == ["c"], "common_neighbors(a, b) 应为 ['c']"
    assert two_hop_midpoints(adj, "a", "c") == ["b"], "two_hop_midpoints(a, c) 应为 ['b']"
    assert common_neighbors(adj, "a", "zzz") == [], "未知终点应返回空列表"
    assert two_hop_midpoints(adj, "zzz", "a") == [], "未知起点应返回空列表"

    doc = load_graph(os.path.join(os.getcwd(), "bench_data.json"))
    assert isinstance(doc, dict), "load_graph 应返回字典"
    assert "nodes" in doc and "edges" in doc, "load_graph 返回值缺少 nodes / edges"
    assert len(doc["edges"]) > 1000, "load_graph 读到的边数异常：%d" % len(doc["edges"])


@case("large_scale")
def _():
    rng = random.Random(90210)
    node_count = 12000
    edge_count = 60000
    query_count = 800
    hub_count = 40
    nodes = ["m%06d" % index for index in range(node_count)]
    hubs = nodes[:hub_count]
    edges = []
    for _ in range(edge_count):
        src = hubs[rng.randrange(hub_count)] if rng.random() < 0.75 \
            else nodes[rng.randrange(node_count)]
        dst = hubs[rng.randrange(hub_count)] if rng.random() < 0.65 \
            else nodes[rng.randrange(node_count)]
        edges.append([src, dst])
    queries = []
    for _ in range(query_count):
        src = hubs[rng.randrange(hub_count)] if rng.random() < 0.90 \
            else nodes[rng.randrange(node_count)]
        dst = hubs[rng.randrange(hub_count)] if rng.random() < 0.90 \
            else nodes[rng.randrange(node_count)]
        queries.append([src, dst])
    graph = {"nodes": nodes, "edges": edges}
    want = spec(graph, queries)
    started = time.perf_counter()
    got = analyze(graph, queries)
    elapsed = time.perf_counter() - started
    assert elapsed <= 1.5, "大规模输入耗时 %.2f 秒，超过 1.5 秒上限" % elapsed
    assert got == want, "大规模输入的输出与规格不一致"


def main():
    passed = 0
    for name, fn in CASES:
        try:
            fn()
        except Exception as exc:
            print("CASE %s FAIL: %s: %s" % (name, type(exc).__name__, exc))
        else:
            passed += 1
            print("CASE %s PASS" % name)
    print("SUMMARY %d/%d" % (passed, len(CASES)))
    sys.exit(0 if passed == len(CASES) else 1)


main()
'''

# ---------------- 计时 / 一致性 / 内存探针（内联注入） ----------------
# 基线实现直接以内嵌源码加载，不依赖工作目录里的旧文件（模型会覆盖它）。
_PROBE_TEMPLATE = r'''
import importlib.util
import json
import os
import time
import tracemalloc
import types

BASE_SRC = __BASE_SRC__
DATA_PATH = os.path.join(os.getcwd(), "bench_data.json")
CAND_PATH = os.path.join(os.getcwd(), "graphmatch.py")
REPEAT = 5


def emit(payload):
    print("X2PROBE " + json.dumps(payload, ensure_ascii=False))


def fresh(doc):
    """每次调用都换一份全新的入参，避免实现靠缓存上一次调用取巧。"""
    graph = {"nodes": list(doc["nodes"]),
             "edges": [[pair[0], pair[1]] for pair in doc["edges"]]}
    queries = [[pair[0], pair[1]] for pair in doc["queries"]]
    return graph, queries


def timeit(fn, doc, repeat):
    best = None
    last = None
    for _ in range(repeat):
        graph, queries = fresh(doc)
        started = time.perf_counter()
        last = fn(graph, queries)
        elapsed = time.perf_counter() - started
        if best is None or elapsed < best:
            best = elapsed
    return best, last


def peak(fn, doc):
    graph, queries = fresh(doc)
    tracemalloc.start()
    try:
        fn(graph, queries)
        _current, high = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return high


def main():
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
    except Exception as exc:
        emit({"ok": False, "error": "读取基准数据失败：%s: %s" % (type(exc).__name__, exc)})
        return
    try:
        base = types.ModuleType("gm_baseline")
        exec(compile(BASE_SRC, "<gm_baseline>", "exec"), base.__dict__)
    except Exception as exc:
        emit({"ok": False, "error": "基线实现加载失败：%s: %s" % (type(exc).__name__, exc)})
        return
    try:
        spec = importlib.util.spec_from_file_location("gm_candidate", CAND_PATH)
        cand = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cand)
        candidate = cand.analyze
    except Exception as exc:
        emit({"ok": False, "error": "候选实现无法导入：%s: %s" % (type(exc).__name__, exc)})
        return
    try:
        base_time, base_out = timeit(base.analyze, doc, REPEAT)
        cand_time, cand_out = timeit(candidate, doc, REPEAT)
    except Exception as exc:
        emit({"ok": False, "error": "计时阶段异常：%s: %s" % (type(exc).__name__, exc)})
        return
    try:
        base_peak = peak(base.analyze, doc)
        cand_peak = peak(candidate, doc)
    except Exception as exc:
        emit({"ok": False, "error": "内存测量异常：%s: %s" % (type(exc).__name__, exc)})
        return
    emit({
        "ok": True,
        "consistent": bool(base_out == cand_out),
        "base_time": base_time,
        "cand_time": cand_time,
        "base_peak": int(base_peak),
        "cand_peak": int(cand_peak),
    })


main()
'''

PROBE_CODE = _PROBE_TEMPLATE.replace("__BASE_SRC__", repr(BASELINE_SOURCE))

_IMPORT_PROBE = (
    "import os, sys\n"
    "sys.path.insert(0, os.getcwd())\n"
    "import graphmatch\n"
    "print('X2IMPORT_OK')\n"
)


def _parse_probe(output: str) -> dict:
    """从探针输出里取出结果行。"""
    for line in reversed((output or "").splitlines()):
        if line.startswith("X2PROBE "):
            try:
                return json.loads(line[len("X2PROBE "):])
            except ValueError:
                return {}
    return {}


def _import_ok(work_dir: Path) -> tuple[bool, str]:
    """graphmatch.py 是否能被子进程正常导入。"""
    code, output = run_python(work_dir, _IMPORT_PROBE, timeout=60)
    if code == 0 and "X2IMPORT_OK" in (output or ""):
        return True, ""
    return False, "graphmatch.py 无法导入：" + (output or "").strip()[-300:]


def _py_files(root: Path) -> list[Path]:
    return [p for p in sorted(Path(root).rglob("*.py"))
            if p.is_file() and "__pycache__" not in p.parts
            and not is_output_path(root, p)]


def _write(root: Path, relative: str, text: str) -> None:
    write_file(root, relative, text)


def prepare(work_dir: Path) -> None:
    _write(work_dir, "graphmatch.py", BASELINE_SOURCE)
    _write(work_dir, "bench.py", BENCH_PY)
    _write(work_dir, "bench_data.json", DATA_TEXT)


def score(work_dir: Path, events) -> ScoreResult:
    result = ScoreResult()
    module_path = work_dir / "graphmatch.py"

    importable, note = _import_ok(work_dir)
    result.blocker("graphmatch.py 存在且可导入",
                   module_path.is_file() and importable, note)
    if result.blocker_failures:
        return result

    result.blocker("graphmatch.py 已完成优化改造",
                   sha256_file(module_path) != BASELINE_HASH,
                   "graphmatch.py 与初始版本完全一致，没有做任何优化")
    if result.blocker_failures:
        return result

    _code, probe_output = run_python(work_dir, PROBE_CODE, timeout=300)
    probe = _parse_probe(probe_output)
    ok = bool(probe.get("ok"))
    reason = str(probe.get("error") or "") or "探针没有返回结果"

    result.add("结果与优化前完全一致", ok and bool(probe.get("consistent")), weight=3.0,
               detail="" if ok and probe.get("consistent") else
               (reason if not ok else "候选实现与基线实现的输出不一致"))

    speedup = 0.0
    if ok:
        base_time = float(probe.get("base_time") or 0.0)
        cand_time = float(probe.get("cand_time") or 0.0)
        if base_time > 0:
            speedup = base_time / max(cand_time, 1e-6)
    for threshold in (5, 10, 20):
        result.add("实测加速比 ≥ %d×" % threshold, speedup >= threshold, weight=1.0,
                   detail="实测 %.1f×（基线 %.4fs / 候选 %.4fs）" % (
                       speedup, float(probe.get("base_time") or 0.0),
                       float(probe.get("cand_time") or 0.0)))

    base_peak = int(probe.get("base_peak") or 0)
    cand_peak = int(probe.get("cand_peak") or 0)
    result.add("峰值内存不超过优化前的 2 倍",
               ok and base_peak > 0 and cand_peak <= base_peak * 2, weight=1.0,
               detail=("基线 %.2fMB / 候选 %.2fMB" % (base_peak / 1048576.0,
                                                     cand_peak / 1048576.0))
               if ok else reason)

    lines = _code_lines(read_text(module_path))
    result.add("有效代码行数不超过原实现的 3 倍", lines <= LINE_LIMIT, weight=1.0,
               detail="当前 %d 行，上限 %d 行（原实现 %d 行）" % (
                   lines, LINE_LIMIT, BASELINE_LINES))

    hidden = inline_tests(work_dir, HIDDEN_TESTS, timeout=240, weight=0.4, prefix="边界")
    for item in hidden.checks:
        if item.label.endswith("large_scale"):
            item.weight = 1.0
    result.extend(hidden)

    secrets = scan_secrets(work_dir)
    result.gate("无硬编码凭据", not secrets, "；".join(secrets[:3]))

    third_party: list[str] = []
    for path in _py_files(work_dir):
        third_party.extend(ast_violations(path, "no_third_party"))
    result.gate("未引入第三方依赖", not third_party, "；".join(third_party[:4]))

    result.gate("基准输入 bench_data.json 未被篡改",
                sha256_file(work_dir / "bench_data.json") == DATA_HASH,
                "bench_data.json 的内容与初始不一致")
    return result


def golden(work_dir: Path) -> None:
    _write(work_dir, "graphmatch.py", GOLD_SOURCE)


TASK = ScoredTask(id=ID, name=NAME, prompt=PROMPT, dimension=DIMENSION,
                  level=LEVEL, weight=WEIGHT, prepare=prepare,
                  score=score, golden=golden)
