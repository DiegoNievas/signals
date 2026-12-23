"""Stamps each page's links to its CSS and JS with a short hash of the file.

Cloudflare tells browsers to keep CSS and JS for hours, so a changed file needs a new address.
Run after editing any of them: python3 scripts/stamp.py   (validate.py fails if a stamp is out of date)
"""
import hashlib, re, sys

PAGES = ("index.html", "signin/index.html", "desk/index.html")
ASSETS = ("assets/site.css", "assets/site.js", "assets/desk.css", "assets/desk.js", "assets/login.js")


def stamp(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:10]


def stamped(page):
    for a in ASSETS:
        page = re.sub(rf'/{re.escape(a)}(\?v=[0-9a-f]*)?"', f'/{a}?v={stamp(a)}"', page)
    return page


def stale(page):
    """Assets this page links to whose stamp isn't current."""
    return [a for a in ASSETS if f'/{a}' in page and f'/{a}?v={stamp(a)}"' not in page]


if __name__ == "__main__":
    for p in PAGES:
        page = open(p).read()
        new = stamped(page)
        if new != page:
            open(p, "w").write(new)
        print(f"{p}: asset stamps {'updated' if new != page else 'already current'}")
    sys.exit(0)
