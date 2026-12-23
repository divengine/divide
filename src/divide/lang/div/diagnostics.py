"""Static checks of Div templates (UI-independent).

Works on the lexer's tokens plus the text, with the template's dialect, and
reports what Div would trip over or silently leave as text:

- blocks the lexer could not close (unclosed loops, orphan ``[/$x]``, an
  ``{ignore}`` without its end) and begin tags left as plain text because
  their end tag is missing (``<!--{``, ``{=``, ``{?(``, ``(#``, ``{% `` ...);
- ``{?( ... )?}`` / ``{/?}`` balance;
- ``{% path %}`` / ``{%% path %%}`` includes that Div cannot resolve. divide
  does not look for the files itself: the app asks Div's own ``getTplPath``
  (``divide.run.render.resolve_includes``) and passes the answers in
  ``includes``; includes without an answer are not reported;
- a broken ``@_DIALECT``;
- malformed JSON in ``{= name: {...} =}``;
- inputs that change from one render to the next (``div.now``, the request's
  ``div.get`` / ``post`` / ``server`` / ``session``, ``_index_random``,
  ``rand()``, ``uniqid()``, ``date()`` without a timestamp ...). These are
  heuristic warnings, not a proof: a template without them can still differ
  between runs (its data, its PHP code), and one with them may be meant so.

Positions are code-point offsets into the text.
"""

from __future__ import annotations

from divide.i18n import _

import bisect
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from divide.lang import divjson
from divide.lang.div.dialect import Dialect
from divide.lang.div.lexer import Token

if TYPE_CHECKING:
    from divide.run.render import IncludeTarget

ERROR, WARNING = "error", "warning"

# Begin tag -> end tag pairs whose begin stays plain text when the end is missing.
# (name, begin key, end key)
_PAIRS = [
    ("comment", "DIV_TAG_COMMENT_BEGIN", "DIV_TAG_COMMENT_END"),
    (_('template variable'), "DIV_TAG_TPLVAR_BEGIN", "DIV_TAG_TPLVAR_END"),
    (_('default replacement'), "DIV_TAG_DEFAULT_REPLACEMENT_BEGIN", "DIV_TAG_DEFAULT_REPLACEMENT_END"),
    ("condition", "DIV_TAG_CONDITIONS_BEGIN_PREFIX", "DIV_TAG_CONDITIONS_BEGIN_SUFFIX"),
    ("formula", "DIV_TAG_FORMULA_BEGIN", "DIV_TAG_FORMULA_END"),
    (_('number format'), "DIV_TAG_NUMBER_FORMAT_PREFIX", "DIV_TAG_NUMBER_FORMAT_SUFFIX"),
    ("include", "DIV_TAG_INCLUDE_BEGIN", "DIV_TAG_INCLUDE_END"),
    (_('preprocessed include'), "DIV_TAG_PREPROCESSED_BEGIN", "DIV_TAG_PREPROCESSED_END"),
    ("iteration", "DIV_TAG_ITERATION_BEGIN_PREFIX", "DIV_TAG_ITERATION_BEGIN_SUFFIX"),
    ("location", "DIV_TAG_LOCATION_BEGIN", "DIV_TAG_LOCATION_END"),
    (_('txt block'), "DIV_TAG_TXT_BEGIN", "DIV_TAG_TXT_END"),
    (_('strip block'), "DIV_TAG_STRIP_BEGIN", "DIV_TAG_STRIP_END"),
    (_('friendly tag'), "DIV_TAG_FRIENDLY_BEGIN", "DIV_TAG_FRIENDLY_END"),
]

# Inside these, begin tags are not Div code (or are already explained). HTML
# comments are not here: Div ignores HTML, so its tags inside them still run.
_OPAQUE = {"div.comment", "div.doc", "div.ignored", "div.friendly", "div.string", "html.string", "div.error"}


@dataclass(frozen=True)
class Diagnostic:
    start: int
    end: int
    severity: str  # "error" | "warning"
    message: str


def _line_end(text: str, pos: int) -> int:
    eol = text.find("\n", pos)
    return len(text) if eol < 0 else eol


class _Checker:
    def __init__(self, text: str, tokens: list[Token], dialect: Dialect, resolved: Mapping[str, "IncludeTarget"]):
        self.text = text
        self.tokens = tokens
        self.T = dialect
        self.dialect = dialect
        self.resolved = resolved
        self.out: list[Diagnostic] = []
        self.starts = {t.start for t in tokens if t.kind.startswith("div.")}
        self.opaque = sorted((t.start, t.end) for t in tokens if t.kind in _OPAQUE)
        self.opaque_starts = [s for s, _ in self.opaque]

    def add(self, start: int, end: int, severity: str, message: str) -> None:
        self.out.append(Diagnostic(start, max(end, start + 1), severity, message))

    def _in_opaque(self, pos: int) -> bool:
        i = bisect.bisect_right(self.opaque_starts, pos) - 1
        return i >= 0 and pos < self.opaque[i][1]

    def run(self) -> list[Diagnostic]:
        self.lexer_errors()
        self.unclosed_pairs()
        self.condition_balance()
        self.includes()
        self.dialect_error()
        self.tplvar_json()
        self.changing_inputs()
        self.out.sort(key=lambda d: (d.start, d.severity != ERROR))
        return self.out

    # ---------------------------------------------------------------- checks
    def lexer_errors(self) -> None:
        T, text = self.T, self.text
        loop_b, loop_e = T["DIV_TAG_LOOP_BEGIN_PREFIX"], T["DIV_TAG_LOOP_END_PREFIX"]
        loop_bs, loop_es = T["DIV_TAG_LOOP_BEGIN_SUFFIX"], T["DIV_TAG_LOOP_END_SUFFIX"]
        ignore_b, ignore_e = T["DIV_TAG_IGNORE_BEGIN"], T["DIV_TAG_IGNORE_END"]
        tokens = self.tokens
        for i, tok in enumerate(tokens):
            if tok.kind != "div.error":
                continue
            frag = text[tok.start : tok.end]
            if loop_e and frag.startswith(loop_e):
                key = frag[len(loop_e) : len(frag) - len(loop_es)] if loop_es else frag[len(loop_e) :]
                self.add(tok.start, tok.end, ERROR, _('{frag} closes a loop that was never opened ({loop_b}{key}{loop_bs})').format(frag=frag, loop_b=loop_b, key=key, loop_bs=loop_bs))
            elif loop_b and frag == loop_b:
                # [$ <var> ] : the variable and the suffix are the next tokens
                end = tok.end
                key = ""
                if i + 1 < len(tokens) and tokens[i + 1].start == tok.end:
                    key = text[tokens[i + 1].start : tokens[i + 1].end]
                    end = tokens[i + 1].end + len(loop_bs)
                opened = text[tok.start : end]
                self.add(tok.start, end, ERROR, _('loop {opened} is never closed with {loop_e}{key}{loop_es}').format(opened=opened, loop_e=loop_e, key=key, loop_es=loop_es))
            elif ignore_b and frag == ignore_b:
                self.add(tok.start, tok.end, ERROR, _('{ignore_b} is never closed with {ignore_e}').format(ignore_b=ignore_b, ignore_e=ignore_e))
            elif frag.strip() == loop_bs:
                continue  # suffix of an unclosed loop, already reported
            else:
                self.add(tok.start, tok.end, ERROR, _('Div syntax error at {frag!r}').format(frag=frag))

    def unclosed_pairs(self) -> None:
        text = self.text
        for name, bkey, ekey in _PAIRS:
            begin, end = self.T[bkey], self.T[ekey]
            if len(begin.strip()) < 2 or not end:
                continue
            single_line = bkey in ("DIV_TAG_INCLUDE_BEGIN", "DIV_TAG_PREPROCESSED_BEGIN", "DIV_TAG_ITERATION_BEGIN_PREFIX")
            pos = text.find(begin)
            while pos >= 0:
                if pos not in self.starts and not self._in_opaque(pos):
                    limit = _line_end(text, pos) if single_line else len(text)
                    if text.find(end, pos + len(begin), limit) < 0:
                        where = _(' on the same line') if single_line else ""
                        self.add(pos, pos + len(begin), ERROR, _('{name} {strip} has no closing {strip2}{where}').format(name=name, strip=begin.strip(), strip2=end.strip(), where=where))
                pos = text.find(begin, pos + len(begin))

    def condition_balance(self) -> None:
        text = self.text
        head, close = self.T["DIV_TAG_CONDITIONS_BEGIN_PREFIX"], self.T["DIV_TAG_CONDITIONS_END"]
        if not head or not close:
            return
        stack: list[Token] = []
        for tok in self.tokens:
            if tok.kind != "div.cond":
                continue
            frag = text[tok.start : tok.end]
            if frag == head:
                stack.append(tok)
            elif frag == close:
                if stack:
                    stack.pop()
                else:
                    self.add(tok.start, tok.end, ERROR, _('{close} closes a condition that was never opened').format(close=close))
        suffix = self.T["DIV_TAG_CONDITIONS_BEGIN_SUFFIX"]
        for tok in stack:
            eol = _line_end(text, tok.start)
            stop = text.find(suffix, tok.start, eol) if suffix else -1
            shown = text[tok.start : stop + len(suffix)] if stop >= 0 else text[tok.start : min(eol, tok.start + 40)].strip()
            self.add(tok.start, tok.end, ERROR, _('condition {shown} is never closed with {close}').format(shown=shown, close=close))

    def includes(self) -> None:
        if not self.resolved:
            return
        for start, end, raw in include_paths(self.text, self.tokens, self.dialect):
            target = self.resolved.get(raw)
            if target is not None and target.file is None:
                self.add(start, end, WARNING, _('Div cannot find the template {path}').format(path=target.path))

    def dialect_error(self) -> None:
        if not self.dialect.error:
            return
        m = re.search(r"@_DIALECT\b[^\n]*", self.text)
        start, end = (m.start(), m.end()) if m else (0, 1)
        self.add(start, end, ERROR, f"dialect: {self.dialect.error}")

    def tplvar_json(self) -> None:
        text = self.text
        begin, end_tag = self.T["DIV_TAG_TPLVAR_BEGIN"], self.T["DIV_TAG_TPLVAR_END"]
        op = self.T["DIV_TAG_TPLVAR_ASSIGN_OPERATOR"]
        tokens = self.tokens
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if tok.kind == "div.tplvar" and text[tok.start : tok.end] == begin:
                # find the operator after the variable name, and the end tag
                j, value_start, close = i + 1, None, None
                depth = 1
                while j < len(tokens):
                    t = tokens[j]
                    frag = text[t.start : t.end]
                    if t.kind == "div.tplvar":
                        if frag == begin:
                            depth += 1
                        elif frag == end_tag:
                            depth -= 1
                            if depth == 0:
                                close = t.start
                                break
                        elif frag.strip() == op and value_start is None:
                            value_start = t.end
                    j += 1
                if value_start is not None and close is not None:
                    self._check_json_value(value_start, close)
                i = j
            i += 1

    def _check_json_value(self, start: int, end: int) -> None:
        raw = self.text[start:end]
        value = raw.strip()
        if not value or value[0] not in "{[":
            return
        if any(t.kind == "json.error" for t in divjson.tokenize(value)):
            return  # not plain JSON (a Div expression or template); Div decides
        offset = start + (len(raw) - len(raw.lstrip()))
        try:
            divjson.loads(value)
        except divjson.DivJsonError as exc:
            at = offset + exc.offset
            self.add(at, min(at + 1, end), WARNING, _('JSON in template variable: {message}').format(message=exc.message))

    def changing_inputs(self) -> None:
        text, seen = self.text, set()
        for tok in self.tokens:
            name = text[tok.start : tok.end]
            if tok.kind == "div.var.builtin":
                message = _changing_var(name)
            elif tok.kind == "div.function":
                message = _changing_call(name, _arg_count(text, tok.end))
            else:
                continue
            if message is None:
                continue
            line = text.count("\n", 0, tok.start)
            if (line, name) in seen:
                continue  # ?$x ... $x? names it twice
            seen.add((line, name))
            self.add(tok.start, tok.end, WARNING, message)


# Values that change at every run, whatever the data.
_RANDOM_CALLS = frozenset({"rand", "mt_rand", "uniqid", "lcg_value", "microtime", "time", "str_shuffle"})
# Calls that use the current time when their timestamp is left out:
# name -> how many arguments make them independent of it.
_CLOCK_CALLS = {"date": 2, "gmdate": 2, "idate": 2, "strftime": 2, "gmstrftime": 2, "mktime": 6, "gmmktime": 6}
_REQUEST = frozenset({"get", "post", "server", "session"})


def _changing_var(name: str) -> str | None:
    if name == "_index_random":
        return _('{name} is a random position: each generation can write a different output').format(name=name)
    parts = name.split(".")
    if len(parts) < 2 or parts[0] != "div":
        return None
    if parts[1] == "now":
        return _('{name} is the time of the render: each generation can write a different output').format(name=name)
    if parts[1] in _REQUEST:
        return _('{name} comes from the PHP request, not from the data: the output depends on how it is rendered').format(name=name)
    return None


def _changing_call(name: str, args: int | None) -> str | None:
    if args is None:
        return None  # not called here
    if name in _RANDOM_CALLS:
        return _('{name}() gives another value at each run: each generation can write a different output').format(name=name)
    if name in _CLOCK_CALLS and args < _CLOCK_CALLS[name]:
        return _('{name}() without a timestamp uses the current time: each generation can write a different output').format(name=name)
    return None


def _arg_count(text: str, pos: int) -> int | None:
    """Arguments of the call whose ``(`` follows ``pos``; None when there is none."""
    i, n = pos, len(text)
    while i < n and text[i] in " \t":
        i += 1
    if i >= n or text[i] != "(":
        return None
    depth, commas, quote, empty = 0, 0, "", True
    while i < n:
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = ""
        elif c in "'\"":
            quote, empty = c, False
        elif c in "([{":
            depth += 1
            if depth > 1:
                empty = False
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                break
        elif c == "," and depth == 1:
            commas += 1
        elif not c.isspace():
            empty = False
        i += 1
    return 0 if empty and not commas else commas + 1


def check(
    text: str,
    tokens: list[Token],
    dialect: Dialect,
    includes: Mapping[str, "IncludeTarget"] | None = None,
) -> list[Diagnostic]:
    """Diagnostics of a template; ``includes``: Div's answers for its include paths."""
    return _Checker(text, tokens, dialect, includes or {}).run()


def include_paths(text: str, tokens: list[Token], dialect: Dialect) -> list[tuple[int, int, str]]:
    """(start, end, path) of the ``{% %}`` / ``{%% %%}`` includes with a literal path.

    Paths built from variables (``{$dir}/file``) are left out: only a render knows them.
    """
    out = []
    for tok in tokens:
        if tok.kind != "div.path":
            continue
        raw = text[tok.start : tok.end].strip()
        before = text[tok.start - 1 : tok.start] if tok.start else " "
        after = text[tok.end : tok.end + 1] or " "
        glued = not before.isspace() or not (after.isspace() or after == dialect["DIV_TAG_PREPROCESSED_SEPARATOR"])
        if raw and not glued and not any(c in raw for c in "{}$<>[]"):
            out.append((tok.start, tok.end, raw))
    return out


def include_at(text: str, tokens: list[Token], dialect: Dialect, offset: int) -> tuple[int, int, str] | None:
    """The include whose tag (``{% `` path `` %}``) contains ``offset``."""
    paths = {start: (start, end, raw) for start, end, raw in include_paths(text, tokens, dialect)}
    for i, tok in enumerate(tokens):
        if tok.start in paths:
            first = tokens[i - 1].start if i and tokens[i - 1].kind == "div.include" else tok.start
            last = tokens[i + 1].end if i + 1 < len(tokens) and tokens[i + 1].kind == "div.include" else tok.end
            if first <= offset <= last:
                return paths[tok.start]
    return None


def line_col(text: str, offset: int) -> tuple[int, int]:
    """1-based line and column of ``offset``."""
    line = text.count("\n", 0, offset) + 1
    return line, offset - (text.rfind("\n", 0, offset) + 1) + 1
