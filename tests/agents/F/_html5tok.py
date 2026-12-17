"""Minimal WHATWG-HTML5 tag tokenizer (start tags + attributes only), following the spec's tokenizer states, so we can see which
elements/attributes a browser would create from an innerHTML string. Python's html.parser is not spec-compliant for broken markup."""
WS = "\t\n\f \r"


def start_tags(s):
    out, i, n, st = [], 0, len(s), "data"
    tag = attrs = name = val = None

    def new_attr(c=""):
        nonlocal name, val
        name, val = c, ""
        attrs.append([name, val])

    def set_name(x):
        attrs[-1][0] = x

    while i < n:
        c = s[i]
        if st == "data":
            if c == "<":
                st = "tagopen"
        elif st == "tagopen":
            if c == "!" or c == "?":
                j = s.find(">", i)
                i = n if j < 0 else j
                st = "data"
            elif c == "/":
                st = "endopen"
            elif c.isalpha():
                tag, attrs, endtag, st = c.lower(), [], False, "tagname"
            else:
                st = "data"
                continue
        elif st == "endopen":
            if c.isalpha():
                tag, attrs, st = None, [], "tagname"
            elif c == ">":
                st = "data"
            else:
                j = s.find(">", i)
                i = n if j < 0 else j
                st = "data"
        elif st == "tagname":
            if c in WS:
                st = "beforeattr"
            elif c == "/":
                st = "selfclose"
            elif c == ">":
                st = "emit"
                continue
            elif tag is not None:
                tag += c.lower()
        elif st == "beforeattr":
            if c in WS:
                pass
            elif c in "/>":
                st = "afterattrname"
                continue
            elif c == "=":
                attrs.append(["=", ""])
                st = "attrname"
            else:
                attrs.append(["", ""])
                st = "attrname"
                continue
        elif st == "attrname":
            if c in WS or c in "/>":
                st = "afterattrname"
                continue
            elif c == "=":
                st = "beforeval"
            else:
                attrs[-1][0] += c.lower()
        elif st == "afterattrname":
            if c in WS:
                pass
            elif c == "/":
                st = "selfclose"
            elif c == "=":
                st = "beforeval"
            elif c == ">":
                st = "emit"
                continue
            else:
                attrs.append(["", ""])
                st = "attrname"
                continue
        elif st == "beforeval":
            if c in WS:
                pass
            elif c == '"':
                st = "dq"
            elif c == "'":
                st = "sq"
            elif c == ">":
                st = "emit"
                continue
            else:
                st = "unq"
                continue
        elif st in ("dq", "sq"):
            if c == ('"' if st == "dq" else "'"):
                st = "afterval"
            else:
                attrs[-1][1] += c
        elif st == "unq":
            if c in WS:
                st = "beforeattr"
            elif c == ">":
                st = "emit"
                continue
            else:
                attrs[-1][1] += c
        elif st == "afterval":
            if c in WS:
                st = "beforeattr"
            elif c == "/":
                st = "selfclose"
            elif c == ">":
                st = "emit"
                continue
            else:
                st = "beforeattr"
                continue
        elif st == "selfclose":
            if c == ">":
                st = "emit"
                continue
            st = "beforeattr"
            continue
        if st == "emit":
            if tag is not None:
                seen, uniq = set(), []
                for k, v in attrs:      # duplicate attributes: the first one wins
                    if k not in seen:
                        seen.add(k)
                        uniq.append((k, v))
                out.append((tag, uniq))
            st = "data"
        i += 1
    return out      # a tag still open at end of input is dropped, as in the spec
