"""``RingScatterPlotItem`` — open-circle sample markers for the VCG loop.

pyqtgraph's :class:`GLScatterPlotItem` draws *filled* discs: its fragment shader fills
the whole point sprite (``if dot(xy,xy) <= 1.0``). MATLAB's loop markers are **open**
circles (``scatter3`` with ``MarkerFaceColor 'none'``), so this subclass swaps in a
fragment shader that keeps only the outer annulus and discards the interior — letting
the thick loop line show through each marker's center, which a background-filled "donut"
could not. Everything else — the vertex shader and the VBO plumbing in ``paint()`` — is
inherited unchanged.

The one load-bearing subtlety: ``paint()`` fetches its program via
``self.getShaderProgram()``, whose base implementation caches on
``GLScatterPlotItem._shaderProgram``. This subclass **redeclares** ``_shaderProgram`` so
its ring program never aliases (or gets aliased by) the base's disc program, and its
``getShaderProgram`` override caches on the subclass.

Imports ``pyqtgraph.opengl``, so import this module only lazily, from inside a builder
already guarded by :func:`~braveheart.gui.plots.gl_support.gl_available`.
"""

from __future__ import annotations

from typing import Any

from OpenGL import GL
from OpenGL.GL import shaders
from pyqtgraph.opengl import GLScatterPlotItem
from pyqtgraph.opengl.items import GLScatterPlotItem as _scatter_mod
from pyqtgraph.Qt import QtGui

#: Inner radius of the ring as a fraction of the marker radius; interior is discarded.
#: 0.55 leaves a clear circle outline without the band reading as a filled dot.
_RING_INNER = 0.55
_INNER2 = _RING_INNER * _RING_INNER


def _ring_fragment(core: bool) -> str:
    """The ring fragment shader — ``in``/``fragColor`` for core, ``varying`` for legacy.

    Identical to pyqtgraph's disc fragment but for the extra ``r2 >= _INNER2`` test that
    punches the hole. The inner radius is baked in (the program compiles once).
    """
    color_in = (
        "in vec4 v_color;\n        out vec4 fragColor;"
        if core
        else "varying vec4 v_color;"
    )
    color_out = "fragColor" if core else "gl_FragColor"
    return f"""
        #ifdef GL_ES
        precision mediump float;
        #endif

        {color_in}
        void main()
        {{
            vec2 xy = (gl_PointCoord - 0.5) * 2.0;
            float r2 = dot(xy, xy);
            if (r2 <= 1.0 && r2 >= {_INNER2}) {color_out} = v_color;
            else discard;
        }}
    """


#: Reuse pyqtgraph's exact vertex shaders (robust to upstream vertex changes); only the
#: fragment shader differs, so the ring tracks future point-sizing fixes upstream.
_RING_CORE = {
    GL.GL_VERTEX_SHADER: _scatter_mod.SHADER_CORE[GL.GL_VERTEX_SHADER],
    GL.GL_FRAGMENT_SHADER: _ring_fragment(core=True),
}
_RING_LEGACY = {
    GL.GL_VERTEX_SHADER: _scatter_mod.SHADER_LEGACY[GL.GL_VERTEX_SHADER],
    GL.GL_FRAGMENT_SHADER: _ring_fragment(core=False),
}


class RingScatterPlotItem(GLScatterPlotItem):  # type: ignore[misc]
    """A :class:`GLScatterPlotItem` that draws open rings instead of filled discs."""

    #: Own program cache — MUST shadow the base's, or a scene that already compiled the
    #: base disc shader would hand this class back the *filled* program.
    _shaderProgram = None

    @staticmethod
    def getShaderProgram() -> Any:  # noqa: N802 (matches pyqtgraph's API)
        klass = RingScatterPlotItem
        if klass._shaderProgram is not None:
            return klass._shaderProgram

        ctx = QtGui.QOpenGLContext.currentContext()
        fmt = ctx.format()
        # Same version/profile selection pyqtgraph's own getShaderProgram makes.
        if ctx.isOpenGLES():
            core = fmt.version() >= (3, 0)
            glsl_version = "#version 300 es\n" if core else "#version 100\n"
        else:
            core = fmt.version() >= (3, 1)
            glsl_version = "#version 140\n" if core else "#version 120\n"
        sources = _RING_CORE if core else _RING_LEGACY

        compiled = [
            shaders.compileShader([glsl_version, v], k) for k, v in sources.items()
        ]
        program = shaders.compileProgram(*compiled)
        GL.glBindAttribLocation(program, 0, "a_position")
        GL.glBindAttribLocation(program, 1, "a_color")
        GL.glBindAttribLocation(program, 2, "a_size")
        GL.glLinkProgram(program)

        klass._shaderProgram = program
        return program


__all__ = ["RingScatterPlotItem"]
