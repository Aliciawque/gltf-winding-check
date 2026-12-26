"""List mirrored and degenerate triangle-mesh nodes in static glTF 2.0 scenes."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import struct
import sys

LIMIT = 32 * 1024 * 1024
TRI = {4, 5, 6}


def load_asset(path):
    with path.open("rb") as f:
        header = f.read(12)
        size = f.seek(0, 2)
        if header[:4] == b"glTF":
            if len(header) != 12:
                raise ValueError("truncated GLB header")
            _, version, total = struct.unpack("<4sII", header)
            if version != 2 or total != size or size < 20:
                raise ValueError("invalid GLB version or declared length")
            f.seek(12)
            length, tag = struct.unpack("<I4s", f.read(8))
            if tag != b"JSON" or length % 4 or length > size - 20 or length > LIMIT:
                raise ValueError("invalid or oversized GLB JSON chunk")
            data = f.read(length)
        else:
            if size > LIMIT:
                raise ValueError("oversized glTF JSON file")
            f.seek(0)
            data = f.read()
    root = json.loads(data.decode("utf-8"))
    if not isinstance(root, dict) or not isinstance(root.get("asset"), dict) or root["asset"].get("version") != "2.0":
        raise ValueError("expected a glTF 2.0 asset")
    return root


def as_array(v, label):
    if not isinstance(v, list):
        raise ValueError(f"{label} must be an array")
    return v


def index(i, count, label):
    if type(i) is not int or not 0 <= i < count:
        raise ValueError(f"invalid {label} index: {i!r}")
    return i


def vector(xs, n):
    if not isinstance(xs, list) or len(xs) != n or any(type(x) not in (int, float) or not math.isfinite(x) for x in xs):
        raise ValueError("invalid transform vector")
    return xs


def local_sign(node):
    if "matrix" not in node:
        xyz = vector(node.get("scale", [1, 1, 1]), 3)
        if "rotation" in node:
            q = vector(node["rotation"], 4)
            if not math.isclose(math.hypot(*q), 1.0, rel_tol=1e-4):
                raise ValueError("rotation must be a unit quaternion")
        if "translation" in node:
            vector(node["translation"], 3)
        return 0 if 0 in xyz else (-1 if sum(v < 0 for v in xyz) % 2 else 1)
    if any(k in node for k in ("scale", "translation", "rotation")):
        raise ValueError("matrix and TRS are mutually exclusive")
    m = vector(node["matrix"], 16)
    if [m[3], m[7], m[11], m[15]] != [0, 0, 0, 1]:
        raise ValueError("matrix is not affine")
    cols = [m[i:i+3] for i in (0, 4, 8)]
    magnitudes = [max(map(abs, c)) for c in cols]
    if 0 in magnitudes:
        return 0
    a, b, c = ([v / s for v in col] for col, s in zip(cols, magnitudes))
    det = math.fsum((a[0]*(b[1]*c[2]-b[2]*c[1]), a[1]*(b[2]*c[0]-b[0]*c[2]), a[2]*(b[0]*c[1]-b[1]*c[0])))
    return 0 if abs(det) <= 1e-12 else (1 if det > 0 else -1)


def inspect(asset):
    nodes = as_array(asset.get("nodes", []), "nodes")
    scenes = as_array(asset.get("scenes", []), "scenes")
    meshes = as_array(asset.get("meshes", []), "meshes")
    if not scenes:
        raise ValueError("no scenes to inspect")
    records, unsupported = [], []
    for s, scene in enumerate(scenes):
        roots = as_array(scene.get("nodes", []), "scene nodes")
        stack, visited = [(n, 1) for n in reversed(roots)], set()
        while stack:
            i, parent = stack.pop()
            i = index(i, len(nodes), "node")
            if i in visited:
                raise ValueError(f"scene {s}: node {i} is reached twice (shared parent or cycle)")
            visited.add(i)
            n = nodes[i]
            sign = parent * local_sign(n)
            stack.extend((child, sign) for child in reversed(as_array(n.get("children", []), "children")))
            if "mesh" not in n:
                continue
            mesh = index(n["mesh"], len(meshes), "mesh")
            primitives = as_array(meshes[mesh]["primitives"], "mesh primitives")
            count = sum(1 for p in primitives if p.get("mode", 4) in TRI)
            if not count:
                continue
            info = {"scene": s, "node": i, "name": n.get("name", ""), "mesh": mesh, "triangle_primitives": count}
            if "skin" in n or "EXT_mesh_gpu_instancing" in n.get("extensions", {}):
                unsupported.append({**info, "reason": "skin" if "skin" in n else "gpu_instancing"})
                continue
            label = {1: "counterclockwise", -1: "clockwise", 0: "degenerate_or_near_singular"}[sign]
            records.append({**info, "winding": label})
    counts = Counter(r["winding"] for r in records)
    return {"scene_count": len(scenes), "clockwise": counts["clockwise"], "counterclockwise": counts["counterclockwise"],
            "degenerate_or_near_singular": counts["degenerate_or_near_singular"], "unsupported": unsupported, "nodes": records}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("asset", type=Path)
    p.add_argument("--reject-mirrored", action="store_true", help="fail if any static triangle node has clockwise winding")
    args = p.parse_args()
    try:
        report = inspect(load_asset(args.asset))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError, struct.error) as e:
        print(f"cannot inspect: {e}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=True))
    if report["unsupported"]:
        return 2
    return int(bool(report["degenerate_or_near_singular"] or (args.reject_mirrored and report["clockwise"])))


if __name__ == "__main__":
    sys.exit(main())
