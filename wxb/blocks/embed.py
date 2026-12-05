"""Embed block types: custom_html (the documented raw-injection surface)."""

from ..registry import register, BlockSpec
from ..render.blocks import props_of


def r_custom_html(node, ctx):
    """RAW by design: html is injected verbatim, css is collected into the page <style>."""
    p = props_of(node)
    return str(p.get("html") or "")


register(BlockSpec(type="custom_html", label="Custom HTML", icon="custom_html", group="Embed Code", order=10,
                   blurb="Raw HTML/CSS injected verbatim into the page",
                   render=r_custom_html, tags=("raw",)))