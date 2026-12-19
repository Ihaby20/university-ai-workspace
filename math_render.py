"""Render ChatGPT-style LaTeX delimiters in Streamlit Markdown."""
import re

# Preserve code examples and existing Markdown math.
_PROTECTED = re.compile(r"(\x60{3}[\s\S]*?\x60{3}|~~~[\s\S]*?~~~|\x60[^\x60\n]*\x60|\$\$[\s\S]*?\$\$|(?<!\\)\$(?!\$)[^$\n]+?(?<!\\)\$)")
_COMMAND = re.compile(r"\\(?:text|frac|dfrac|tfrac|times|cdot|sum|int|sqrt|left|right|begin|end|alpha|beta|gamma|theta|lambda|pi|sigma|Delta|infty|overline|mathbf|mathrm|operatorname|leq|geq|neq|approx|pm)\b")

def display_math(body):
    return "\n\n$$\n" + body.strip() + "\n$$\n\n"

def normalize_brackets(text):
    # Copied equations sometimes lose the backslashes on the outer brackets.
    result = []
    pos = 0
    while pos < len(text):
        start = text.find("[", pos)
        if start < 0:
            result.append(text[pos:])
            break
        result.append(text[pos:start])
        depth, end = 1, start + 1
        while end < len(text) and depth:
            if text[end] in "[]" and text[end - 1] != "\\":
                depth += 1 if text[end] == "[" else -1
            end += 1
        if depth:
            result.append(text[start:])
            break
        body = text[start + 1:end - 1]
        is_link = end < len(text) and text[end] in "(["
        escaped = start > 0 and text[start - 1] == "\\"
        if not is_link and not escaped and _COMMAND.search(body):
            result.append(display_math(body))
        else:
            result.append(text[start:end])
        pos = end
    return "".join(result)

def render_math(text):
    if not text:
        return text
    parts = _PROTECTED.split(text)
    for i in range(0, len(parts), 2):
        part = re.sub(r"\\\[([\s\S]*?)\\\]", lambda m: display_math(m.group(1)), parts[i])
        part = re.sub(r"\\\(([\s\S]*?)\\\)", lambda m: "$" + m.group(1).strip() + "$", part)
        subparts = _PROTECTED.split(part)
        parts[i] = "".join(normalize_brackets(piece) if j % 2 == 0 else piece
                           for j, piece in enumerate(subparts))
    return "".join(parts)
