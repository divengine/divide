"""Colour themes: every colour divide draws, in one place.

The palettes (Turbo Pascal, Turbo C, Free Pascal, Modern dark, the phosphor
screens), their roles and the colour logic are TurboFrame's
(``turboframe.ui.themes``): a ``Palette`` has its 16 ANSI colours, the chrome
of textual-vision's widgets, the roles of the desktop's windows and the
colours of the syntax roles; ``set_ansi16`` snaps them to the 16 ANSI colours.

divide adds what is its own: which syntax role, and which attributes, each of
its token kinds takes (its lexers', ``divide.lang.*``, and tree-sitter's), the
attributes that tell them apart on a phosphor screen, and the CSS names
``$divide-<role>`` (the same values as TurboFrame's ``$tf-<role>``).
A theme's label and description are msgids: show ``turboframe.i18n._(label)``.
"""

from __future__ import annotations

from turboframe.ui.themes import (CGA, DEFAULT, DEPTH_LABELS, DEPTHS, PHOSPHOR_ATTRS, PHOSPHORS, SLOTS,
                                  SYNTAX_ROLES, THEMES, TOKENS, UI_ROLES, Palette, add_css_alias, ansi16, current,
                                  get, set_ansi16, token, use)

__all__ = ["CGA", "DEFAULT", "DEPTH_LABELS", "DEPTHS", "PHOSPHOR_ATTRS", "PHOSPHORS", "SLOTS", "SYNTAX_ROLES",
           "THEMES", "TOKENS", "UI_ROLES", "Palette", "ansi16", "current", "get", "set_ansi16", "use"]

add_css_alias("divide")  # divide's CSS says $divide-<role>

B = {"bold": True}

# divide's token kinds: the lexers' (divide.lang.*) and tree-sitter's (php.*, ts.*); TurboFrame's own
# (diag.*, diff.*) are already there.
token("keyword", "div.var.def", "div.loop", "div.cond", "div.keyword", "div.capsule", "div.location",
     "div.include", "div.tplvar", "json.key", "php.keyword", "php.constructor", **B)
token("name", "div.property", "div.function", "php.function", "php.function.builtin", "php.function.method")
token("variable", "div.replace", "div.var", "div.key", "div.property.value", "php.variable", "php.property")
token("variable", "json.ref", "php.variable.builtin", **B)
token("builtin", "div.var.builtin")
token("string", "div.string", "html.string", "json.string", "php.string")
token("string", "div.path", underline=True)
token("type", "php.type", "php.type.builtin")
token("number", "div.number", "json.number", "php.number")
token("constant", "div.constant", "json.constant", "php.constant", "html.entity")
token("constant", "php.constant.builtin", **B)
token("modifier", "div.modifier", "div.format")
token("comment", "div.comment", "div.ignored", "div.friendly", "html.comment", "json.comment", "php.comment")
token("comment", "div.doc", **B)
token("operator", "div.operator", "php.operator")
token("punct", "div.punct", "json.punct")
token("special", "div.special")
token("special", "div.subparser", "div.multirep", "div.macro", "php.tag", **B)
token("markup", "html.tag", "html.attr")
token("module", "php.module", "php.module.builtin")
# tree-sitter's other grammars (divide.lang.treesitter: Textual's queries, captures as ts.*)
token("keyword", "ts.keyword", "ts.keyword.operator", "ts.conditional", "ts.storageclass", "ts.import", "ts.include",
     "ts.media", "ts.charset", "ts.keyframes", "ts.supports", "ts.namespace", "ts.preproc", "ts.toml.type",
     "ts.heading", "ts.markup.heading", **B)
token("markup", "ts.tag", "ts.markup")
token("name", "ts.tag.attribute", "ts.attribute", "ts.property", "ts.css.property", "ts.yaml.field", "ts.field",
     "ts.label", "ts.function", "ts.function.builtin", "ts.function.method", "ts.function.call", "ts.constructor")
token("string", "ts.string", "ts.string.special", "ts.string.special.symbol", "ts.text.literal", "ts.markup.raw")
token("string", "ts.text.uri", "ts.link.uri", "ts.markup.link", underline=True)
token("special", "ts.string.escape", "ts.link.label", "ts.embedded", "ts.punctuation.special")
token("comment", "ts.comment")
token("number", "ts.number", "ts.float", "ts.toml.datetime")
token("constant", "ts.constant", "ts.boolean")
token("constant", "ts.constant.builtin", **B)
token("type", "ts.type", "ts.type.builtin", "ts.type.definition", "ts.type.qualifier")
token("variable", "ts.variable", "ts.parameter")
token("variable", "ts.variable.builtin", **B)
token("operator", "ts.operator")
token("punct", "ts.punctuation.bracket", "ts.punctuation.delimiter", "ts.tag.delimiter", "ts.list.marker",
     "ts.heading.marker")
# INI and CSV (divide.lang.plain): a column in each colour, in turn
token("keyword", "ini.section", **B)
token("name", "ini.key")
token("string", "ini.string")
token("number", "ini.number")
token("constant", "ini.constant")
token("comment", "ini.comment")
token("operator", "ini.operator")
for _n, _role in enumerate(("keyword", "string", "number", "name", "type", "constant")):
    token(_role, f"csv.col{_n}")
token("punct", "csv.sep")
token("error", "ts.error", "ts.html.end_tag_error", "ts.toml.error", bg="error-bg")
token("error", "div.error", "json.error", bg="error-bg", **B)
token("focus", "dialector.focus", bg="focus-bg", **B)
token("inserted", "trace.new", bg="inserted-bg", **B)  # what a mutation wrote
token("deleted", "trace.old", bg="deleted-bg", **B)  # what it took away

# What hue told apart, told apart otherwise on a phosphor screen: comments in italics, what a mutation took
# away struck through (TurboFrame's: a warning underlined, an error bold, a deleted diff line struck through).
PHOSPHOR_ATTRS.update({
    "div.comment": {"italic": True}, "html.comment": {"italic": True}, "php.comment": {"italic": True},
    "json.comment": {"italic": True}, "ts.comment": {"italic": True}, "ini.comment": {"italic": True},
    "trace.old": {"strike": True},
})
