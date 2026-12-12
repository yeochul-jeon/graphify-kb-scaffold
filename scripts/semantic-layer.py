#!/usr/bin/env python3
"""graph.json 의 semantic 층(``graphify update`` 가 다시 만들 수 없는 부분)을 뽑고 되살린다.

하위 명령:
  export   graph.json → semantic-layer.json (내용이 같으면 쓰지 않음)
  restore  semantic-layer.json → 시작 graph.json (있으면 거부, --force 로 덮어씀)
  check    graph.json 의 층 투영에 층 파일의 모든 레코드가 그대로 있는지 대조 (exit 0/1/2)

층의 정의 (계획서 docs/plan/plans/2026-12-12-g2-graph-json-semantic-layer.md §설계):
  S = _origin=="semantic" 노드들의 비어 있지 않은 source_file 집합
  노드 = semantic 노드 ∪ source_file∈S 인 ast 노드 ∪ 층 링크 끝점·hyperedge 구성원 노드
  링크 = semantic 링크 ∪ (source_file∈S 이거나 한쪽 끝이 source_file∈S 인 ast 노드) 인 ast 링크
         (_origin 없는 wikilink 는 rebuild-cross-edges.py 가 재생성하므로 제외)
  hyperedge 전부 (nodes 는 정렬한 사본)
  링크는 graph.json 의 방향 그대로 저장한다 — 무방향 그래프여도 엔진이 _src/_tgt 로 실제 방향을
  되살려 쓴다(graphify export.py:416-424). 방향 정규화(min,max)는 정렬 키에만 쓴다.

check 는 semantic 노드·semantic 링크(방향 포함)·hyperedge 만 전체 내용으로 대조한다. AST 레코드는
문서 편집으로 정상적으로 바뀌거나 사라지므로 대조하지 않고, «AST 재추출이 돌았는지»(ast 노드 수)만 본다.

손실 수락: check 가 손실을 graphify-out/.semantic_layer_loss.txt 에 원천 파일별로 적는다.
  SEMANTIC_LAYER_ACCEPT_LOSS=<목록 파일> 이면 목록에 든 source_file 이 소유한 손실만 수락한다
  (각 줄 첫 탭 앞 칸이 source_file, # 줄·빈 줄 무시 — 손실 파일을 고쳐 그대로 넘길 수 있다).
  링크·hyperedge 는 자기 source_file 이 목록에 있거나, 그래프에서 빠진 끝점·구성원 노드의
  source_file 이 목록에 있을 때 수락한다. 수락 중에는 손실 파일을 쓰지 않는다(목록을 덮지 않게).
  source_file 이 없는 레코드는 «<no-source>» 로 적고 수락한다.
  semantic 링크 끝점·hyperedge 구성원이 그래프에 없으면 그 노드를 잃은 노드로 함께 보고한다.

표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GRAPH = ROOT / "graphify-out" / "graph.json"
DEFAULT_LAYER = ROOT / "graphify-out" / "semantic-layer.json"
FORMAT = "graphify-kb-semantic-layer/1"
NO_SOURCE = "<no-source>"  # source_file 이 비었거나 없는 레코드의 손실 보고·수락 목록 표기

# 재클러스터링 때마다 바뀌는 노드 필드. 층에서 뺀다. — T3 에서 확정.
VOLATILE_NODE_KEYS = {"community", "community_name"}


# ---------- 공통 ----------

def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dump_bytes(obj) -> bytes:
    return (json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def atomic_write(path: Path, data: bytes, verify=None) -> None:
    """같은 폴더 임시 파일에 쓰고(verify 가 있으면 검사) os.replace 로 옮긴다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        umask = os.umask(0)
        os.umask(umask)
        os.chmod(tmp, 0o666 & ~umask)  # mkstemp 의 0600 대신 일반 파일 권한
        if verify is not None:
            verify(Path(tmp))
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def sha_file(layer: Path) -> Path:
    return layer.parent / ".semantic_layer_sha"


def write_sha(layer: Path) -> str:
    digest = hashlib.sha256(layer.read_bytes()).hexdigest()
    sha_file(layer).write_text(digest + "\n", encoding="utf-8")
    return digest


def link_key(link: dict) -> tuple:
    s, t = link["source"], link["target"]
    return (min(s, t), max(s, t), link.get("relation"))


def hyperedge_key(h: dict) -> str:
    """hyperedge 식별 키. id 가 없는 hyperedge 가 실측 1개 있어(2026-12-12) 구성원 해시로 대신한다."""
    if h.get("id"):
        return h["id"]
    basis = json.dumps(sorted(h.get("nodes") or []), sort_keys=True)
    return "noid:" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def canon(rec) -> str:
    """레코드의 정렬 JSON — 비교·정렬 동점 제거용."""
    return json.dumps(rec, sort_keys=True, ensure_ascii=False)


def undirected_copy(link: dict) -> dict:
    """비교용 사본: source<=target 이 되게 교환. 저장에는 쓰지 않는다(모듈 docstring 참고)."""
    if link["source"] <= link["target"]:
        return link
    c = dict(link)
    c["source"], c["target"] = link["target"], link["source"]
    return c


def link_cmp(link: dict, directed: bool) -> str:
    return canon(link if directed else undirected_copy(link))


def norm_node(n: dict) -> dict:
    return {k: v for k, v in n.items() if k not in VOLATILE_NODE_KEYS}


def norm_hyperedge(h: dict) -> dict:
    c = dict(h)
    c["nodes"] = sorted(h.get("nodes") or [])
    return c


def origin_counts(items) -> str:
    c = Counter(x.get("_origin") or "none" for x in items)
    return ",".join(f"{k}={c[k]}" for k in sorted(c))


# ---------- export ----------

def build_layer(g: dict) -> dict:
    directed = bool(g.get("directed"))
    nodes_by_id = {n["id"]: n for n in g["nodes"]}
    S = {
        n["source_file"] for n in g["nodes"]
        if n.get("_origin") == "semantic" and isinstance(n.get("source_file"), str) and n["source_file"]
    }

    sem_nodes = {n["id"] for n in g["nodes"] if n.get("_origin") == "semantic"}
    ast_in_s = {n["id"] for n in g["nodes"] if n.get("_origin") == "ast" and n.get("source_file") in S}
    links = [
        l for l in g["links"]
        if l.get("_origin") == "semantic"
        or (l.get("_origin") == "ast"
            and (l.get("source_file") in S or l["source"] in ast_in_s or l["target"] in ast_in_s))
    ]
    hyperedges = [norm_hyperedge(h) for h in g.get("hyperedges") or []]

    referenced = set()
    for l in links:
        referenced.add(l["source"])
        referenced.add(l["target"])
    for h in hyperedges:
        referenced.update(h.get("nodes") or [])

    node_ids = sem_nodes | ast_in_s | {i for i in referenced if i in nodes_by_id}
    nodes = [norm_node(nodes_by_id[i]) for i in node_ids]
    nodes.sort(key=lambda n: (n["id"], canon(n)))
    links.sort(key=lambda l: (*link_key(l)[:2], l.get("relation") or "", link_cmp(l, directed), canon(l)))
    hyperedges.sort(key=lambda h: (hyperedge_key(h), canon(h)))

    gm = g.get("graph") or {}
    return {
        "format": FORMAT,
        "source_graph": {
            "graphify_version": gm.get("graphify_version"),
            "schema_version": gm.get("schema_version"),
        },
        "directed": g.get("directed"),
        "multigraph": g.get("multigraph"),
        "nodes": nodes,
        "links": links,
        "hyperedges": hyperedges,
    }


def cmd_export(args) -> int:
    graph, layer_path = Path(args.graph), Path(args.layer)
    layer = build_layer(load_json(graph))
    data = dump_bytes(layer)
    if layer_path.exists() and layer_path.read_bytes() == data:
        state = "unchanged"
    else:
        atomic_write(layer_path, data)
        state = "written"
    write_sha(layer_path)
    print(
        f"export {state}: {layer_path} nodes={len(layer['nodes'])}({origin_counts(layer['nodes'])}) "
        f"links={len(layer['links'])}({origin_counts(layer['links'])}) "
        f"hyperedges={len(layer['hyperedges'])} bytes={len(data)}"
    )
    return 0


# ---------- restore ----------

def cmd_restore(args) -> int:
    graph, layer_path = Path(args.graph), Path(args.layer)
    if graph.exists() and not args.force:
        print(f"restore refused: {graph} exists (use --force to overwrite)", file=sys.stderr)
        return 2
    layer = load_json(layer_path)
    if layer.get("format") != FORMAT:
        print(f"restore refused: unknown layer format {layer.get('format')!r}", file=sys.stderr)
        return 2
    sg = layer.get("source_graph") or {}
    out = {
        "directed": layer["directed"],
        "multigraph": layer["multigraph"],
        "graph": {
            "schema_version": sg.get("schema_version"),
            "graphify_version": sg.get("graphify_version"),
            "hyperedges": layer["hyperedges"],
        },
        "nodes": layer["nodes"],
        "links": layer["links"],
        "hyperedges": layer["hyperedges"],
    }
    want = (len(layer["nodes"]), len(layer["links"]), len(layer["hyperedges"]))

    def verify(tmp: Path) -> None:
        back = load_json(tmp)
        got = (len(back["nodes"]), len(back["links"]), len(back["hyperedges"]))
        if got != want:
            raise SystemExit(f"restore verify failed: got {got}, want {want}")

    # 순서: 표지 → 상태 파일 삭제 → graph.json 게시. 중간에 끊겨도 표지가 남아 다음 빌드가 복원을 이어 간다.
    # 표지 내용 = 복원에 쓴 층의 sha256 (빌드 스크립트가 현재 층과 대조). sha 파일은 쓰지 않는다 —
    # check 를 통과한 뒤 export 가 쓴다. 표지는 빌드 스크립트가 export 뒤 지운다.
    marker = graph.parent / ".semantic_layer_restore_pending"
    marker.write_text(hashlib.sha256(layer_path.read_bytes()).hexdigest() + "\n", encoding="utf-8")
    print(f"marker: {marker}")
    for name in ("manifest.json", ".graphify_build_state.json"):
        p = graph.parent / name
        if p.exists():
            p.unlink()
            print(f"removed: {p}")
    atomic_write(graph, json.dumps(out, ensure_ascii=False).encode("utf-8"), verify=verify)
    print(f"restore: {graph} nodes={want[0]} links={want[1]} hyperedges={want[2]}")
    return 0


# ---------- check ----------

def read_accept_list(path: Path) -> set:
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        out.add(line.split("\t")[0].strip())
    return out


def cmd_check(args) -> int:
    graph, layer_path, root = Path(args.graph), Path(args.layer), Path(args.root)
    accept_env = os.environ.get("SEMANTIC_LAYER_ACCEPT_LOSS")
    accepted_sfs = None
    if accept_env:
        if not Path(accept_env).is_file():
            print(f"error: SEMANTIC_LAYER_ACCEPT_LOSS={accept_env!r} — 수락할 source_file 목록 파일 경로를 넘길 것 "
                  f"(예: SEMANTIC_LAYER_ACCEPT_LOSS=graphify-out/.semantic_layer_loss.txt)", file=sys.stderr)
            return 2
        accepted_sfs = read_accept_list(Path(accept_env))

    g = load_json(graph)
    layer = load_json(layer_path)
    proj = build_layer(g)

    # 대조 대상: semantic 노드·semantic 링크(방향 포함, 정렬 JSON 전체)·hyperedge(구성원 정렬).
    # AST 레코드는 문서 편집으로 정상적으로 바뀌거나 사라지므로 대조하지 않는다.
    def semantic_only(recs):
        return [r for r in recs if r.get("_origin") == "semantic"]

    keyfn = {
        "nodes": lambda n: canon(norm_node(n)),
        "links": canon,
        "hyperedges": lambda h: canon(norm_hyperedge(h)),
    }
    pick = {"nodes": semantic_only, "links": semantic_only, "hyperedges": list}
    missing = {}
    for k in ("nodes", "links", "hyperedges"):
        avail = Counter(keyfn[k](r) for r in pick[k](proj[k]))
        missing[k] = []
        for r in pick[k](layer[k]):
            c = keyfn[k](r)
            if avail[c] > 0:
                avail[c] -= 1
            else:
                missing[k].append(r)

    g_ids = {n["id"] for n in g["nodes"]}
    layer_nodes = {n["id"]: n for n in layer["nodes"]}

    # semantic 링크 끝점·hyperedge 구성원이 그래프에 실제로 있는지 — 없으면 잃은 노드로 보고한다.
    lost_ids = {n["id"] for n in missing["nodes"]}
    referenced = set()
    for l in layer["links"]:
        if l.get("_origin") == "semantic":
            referenced.update((l["source"], l["target"]))
    for h in layer["hyperedges"]:
        referenced.update(h.get("nodes") or [])
    for i in sorted(referenced - g_ids - lost_ids):
        missing["nodes"].append(layer_nodes.get(i, {"id": i}))

    def own_sf(r):
        return r.get("source_file") or NO_SOURCE

    node_sf = {i: own_sf(n) for i, n in layer_nodes.items()}

    def accept_sfs(k, r):
        """이 손실을 수락하게 하는 source_file 들: 소유 원천 + 그래프에서 빠진 끝점·구성원의 원천."""
        sfs = {own_sf(r)}
        ends = []
        if k == "links":
            ends = [r["source"], r["target"]]
        elif k == "hyperedges":
            ends = list(r.get("nodes") or [])
        sfs |= {node_sf.get(i, NO_SOURCE) for i in ends if i not in g_ids}
        return sfs

    def ident(k, r):
        if k == "nodes":
            return r["id"]
        if k == "links":
            return f"{r['source']}|{r['target']}|{r.get('relation')}"
        return hyperedge_key(r)

    g_ast = sum(1 for n in g["nodes"] if n.get("_origin") == "ast")
    l_ast = sum(1 for n in layer["nodes"] if n.get("_origin") == "ast")
    ast_fail = g_ast <= l_ast

    print(
        f"check: layer nodes={len(layer['nodes'])} links={len(layer['links'])} "
        f"hyperedges={len(layer['hyperedges'])}; graph ast_nodes={g_ast} layer ast_nodes={l_ast}"
    )
    if ast_fail:
        print(f"FAIL: graph ast nodes {g_ast} <= layer ast nodes {l_ast} (AST 재추출이 돌지 않음)")

    loss_path = layer_path.parent / ".semantic_layer_loss.txt"
    write_loss = accepted_sfs is None  # 수락 중에는 손실 파일(=수락 목록일 수 있음)을 건드리지 않는다
    remaining = {k: [] for k in missing}
    if any(missing.values()):
        per_sf = {}
        for k, recs in missing.items():
            for r in recs:
                per_sf.setdefault(own_sf(r), Counter())[k] += 1
        rows = []
        for sf in sorted(per_sf):
            on_disk = "-" if sf == NO_SOURCE else ("yes" if (root / sf).exists() else "no")
            c = per_sf[sf]
            rows.append(f"{sf}\t{on_disk}\t{c['nodes']}\t{c['links']}\t{c['hyperedges']}")
        if write_loss:
            loss_path.write_text(
                "# semantic 층 손실 — check 가 씀. 열: source_file(소유 원천) · 디스크에 있음 · 잃은 노드 · 링크 · hyperedge\n"
                "# 수락하려면 수락할 줄만 남기고 SEMANTIC_LAYER_ACCEPT_LOSS=<이 파일> 로 다시 빌드\n"
                + "\n".join(rows) + "\n",
                encoding="utf-8",
            )
        total = {k: len(v) for k, v in missing.items()}
        print(f"loss: nodes={total['nodes']} links={total['links']} hyperedges={total['hyperedges']} "
              f"in {len(rows)} source files" + (f" -> {loss_path}" if write_loss else " (수락 중 — 손실 파일 안 씀)"))
        for row in rows[:20]:
            print("  " + row.replace("\t", " · "))
        if len(rows) > 20:
            print(f"  ... {len(rows) - 20} more (see {loss_path})")
        for k, recs in missing.items():
            for r in recs:
                if accepted_sfs is None or not (accept_sfs(k, r) & accepted_sfs):
                    remaining[k].append(ident(k, r))
        if accepted_sfs is not None:
            acc = {k: len(missing[k]) - len(remaining[k]) for k in missing}
            print(f"accepted (SEMANTIC_LAYER_ACCEPT_LOSS={accept_env}): "
                  f"nodes={acc['nodes']} links={acc['links']} hyperedges={acc['hyperedges']}")
        for k in ("nodes", "links", "hyperedges"):
            if remaining[k]:
                print(f"FAIL: missing {k}={len(remaining[k])} first10={remaining[k][:10]}")
        if any(remaining.values()):
            print("이름을 바꾼 파일이면 /graphify --update 로 새 경로를 다시 추출해야 semantic 노드가 돌아온다. "
                  f"의도한 손실이면 {loss_path} 에서 수락할 줄만 남기고 "
                  f"SEMANTIC_LAYER_ACCEPT_LOSS={loss_path} 로 다시 실행할 것. "
                  "원인을 되돌린 뒤(예: git mv 원복) cp graphify-out/.graph.prev.json graphify-out/graph.json 하고 다시 빌드하면 "
                  "마지막으로 성공한 빌드의 그래프로 돌아간다.")
    elif write_loss and loss_path.exists():
        loss_path.unlink()

    if ast_fail or any(remaining.values()):
        return 1
    if any(missing.values()):
        print("WARNING: 목록에 든 원천의 손실만 있어 수락하고 exit 0")
        return 0
    print("ok")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["export", "restore", "check"])
    ap.add_argument("--graph", default=str(DEFAULT_GRAPH))
    ap.add_argument("--layer", default=str(DEFAULT_LAYER))
    ap.add_argument("--root", default=str(ROOT), help="check 손실 목록의 «디스크에 있음» 판정 기준 폴더")
    ap.add_argument("--force", action="store_true", help="restore: 기존 graph.json 덮어쓰기")
    args = ap.parse_args(argv)
    return {"export": cmd_export, "restore": cmd_restore, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
