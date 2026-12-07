#!/usr/bin/env python3
"""Check this skill against the live production stylesheet.

MAINTAINER TOOL. If you are using the design system to build something, you
do not need this - just load tokens.css and starter.css and get on with it.
This is for whoever keeps the skill in step with the web app.

tokens.css, starter.css and the brand assets are copies of what the app ships.
This script proves they are still identical, so drift is caught by a command
instead of by someone remembering.

    python verify.py path/to/AI-Impact-Network-main

Exit code 0 if everything matches, 1 if anything drifted. Safe to run in CI.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REPO = os.path.join(HERE, "..", "AI-Impact-Network-main")


def norm(s):
    """Whitespace-insensitive comparison: formatting is not drift."""
    return re.sub(r"\s+", " ", s).strip()


def declarations(css_text):
    """Every --token: value; pair inside the first :root block."""
    block = css_text[css_text.index(":root"):]
    block = block[block.index("{") + 1: block.index("}")]
    return {k: norm(v) for k, v in re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", block)}


def rules(css_text):
    """Top-level blocks as (selector, body) with comments stripped."""
    css_text = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
    out, i, n = [], 0, len(css_text)
    while i < n:
        if css_text[i] in " \n\t":
            i += 1
            continue
        if "{" not in css_text[i:]:
            break
        j = css_text.index("{", i)
        sel = norm(css_text[i:j])
        depth, k = 0, j
        while k < n:
            if css_text[k] == "{":
                depth += 1
            elif css_text[k] == "}":
                depth -= 1
                if depth == 0:
                    k += 1
                    break
            k += 1
        body = css_text[j + 1:k - 1]
        if sel.startswith("@"):
            for s2, b2 in rules(body):
                out.append((sel + " " + s2, b2))
        else:
            out.append((sel, norm(body)))
        i = k
    return out


def main():
    repo = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_REPO
    live_path = os.path.join(repo, "src", "app", "globals.css")

    if not os.path.isfile(live_path):
        print("Could not find %s" % os.path.normpath(live_path))
        print()
        print("This tool compares the skill against the source web")
        print("repository, so it needs a checkout of it:")
        print()
        print("    python verify.py path/to/AI-Impact-Network-main")
        print()
        print("You only need this if you maintain the skill. To USE the design")
        print("system, load references/tokens.css and references/starter.css -")
        print("see references/setup.md.")
        return 1

    live = open(live_path, encoding="utf-8").read()
    problems = []

    # --- tokens -------------------------------------------------------
    skill_tokens = declarations(open(os.path.join(HERE, "references", "tokens.css"), encoding="utf-8").read())
    live_tokens = declarations(live)

    for name, value in skill_tokens.items():
        if name not in live_tokens:
            problems.append("token %s is in the skill but no longer in globals.css" % name)
        elif live_tokens[name] != value:
            problems.append("token %s: skill has %r, globals.css has %r" % (name, value, live_tokens[name]))
    for name in live_tokens:
        if name not in skill_tokens:
            problems.append("token %s is new in globals.css and missing from the skill" % name)

    print("tokens:  %d checked" % len(live_tokens))

    # --- starter rules ------------------------------------------------
    live_rules = {}
    for sel, body in rules(live):
        live_rules.setdefault(sel, []).append(body)

    starter = rules(open(os.path.join(HERE, "references", "starter.css"), encoding="utf-8").read())
    for sel, body in starter:
        if sel not in live_rules:
            problems.append("rule %r is in starter.css but no longer in globals.css" % sel)
        elif body not in live_rules[sel]:
            problems.append("rule %r differs from globals.css" % sel)

    print("rules:   %d checked" % len(starter))

    # --- brand assets -------------------------------------------------
    import hashlib

    def sha(p):
        return hashlib.sha256(open(p, "rb").read()).hexdigest()

    checked = 0
    for name in sorted(os.listdir(os.path.join(HERE, "assets"))):
        # assets/fonts/ holds the two typefaces and their OFL licences.
        # They come from fontsource, not from the web repo, so there is
        # nothing to compare them against here.
        if not os.path.isfile(os.path.join(HERE, "assets", name)):
            continue
        live_asset = os.path.join(repo, "public", "brand", name)
        if not os.path.isfile(live_asset):
            problems.append("asset %s is not in public/brand/" % name)
            continue
        if sha(os.path.join(HERE, "assets", name)) != sha(live_asset):
            problems.append("asset %s differs from public/brand/%s" % (name, name))
        checked += 1
    print("assets:  %d checked" % checked)

    print()
    if problems:
        print("DRIFT (%d):" % len(problems))
        for p in problems:
            print("  - %s" % p)
        print()
        print("Regenerate the affected reference file from globals.css, or")
        print("revert the change in the app if it was not intended.")
        return 1

    print("OK - the skill matches the live app.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
