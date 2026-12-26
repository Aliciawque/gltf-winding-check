# glTF Winding Check

Find triangle-mesh nodes which inherit a reflected transform in a static
glTF 2.0 scene. A node with a positive local scale can still be mirrored by
its parent; two reflections cancel. Inspect each node instance, rather than
deduplicating by mesh ID or grepping for negative scale values.

Run with Python 3.10+; no dependencies:

    python gltf_winding_check.py model.glb
    python gltf_winding_check.py model.gltf --reject-mirrored
    python -m unittest discover -s tests -v

Reports JSON for every scene and triangle-bearing static mesh node, including
triangle strips and fans. Count units are scene/node pairs, not triangles;
shared meshes can appear multiple times. Names are labels, not identifiers.
A negative world determinant means clockwise front faces, which is legal in
[glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#instantiation).
Use the optional rejection switch only for a pipeline that requires no
mirrors. A zero TRS scale is degenerate. For matrices, the determinant is
computed after normalizing each linear column by its largest absolute entry;
absolute normalized determinant at or below 1e-12 is flagged as near singular.
Signs are propagated through the hierarchy, so very small but nonzero TRS
scales do not underflow in a determinant multiplication.

- Exit 0: inspection succeeded with no degenerate nodes or policy failures.
- Exit 1: degeneracy or, with `--reject-mirrored`, a mirror.
- Exit 2: invalid input or encountered skinned/GPU-instanced triangle nodes
  that this tool does not classify. Inspect the unsupported list.

This is a static, base-transform preflight, not a validator or renderer. It
does not inspect animation keyframes, skin deformation, indices or normals,
material culling, external URIs, or extension-defined scene behavior. A mirror
report is not evidence that a viewer draws the wrong winding. The built-in
tests use synthetic node metadata, not renderable geometry. For an independent
renderable control, see Khronos's
[NegativeScaleTest](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/e124e8d8d7330a5372bc2b4d00d39a4a9d7997ea/Models/NegativeScaleTest);
it is not included in this package. At the pinned revision both the GLB and
the glTF yield 4 clockwise and 7 counterclockwise scene/node pairs, with no
degenerate or unsupported pairs. The default command exits 0; adding
`--reject-mirrored` exits 1. This is a metadata-only comparison; the files
were not rendered.

MIT license.
