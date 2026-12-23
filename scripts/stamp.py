"""Stamps index.html's links to assets/site.css and assets/site.js with a short hash of each file.

Cloudflare tells browsers to keep CSS and JS for hours, so a changed file needs a new address.
Run after editing either file: python3 scripts/stamp.py   (validate.py fails if a stamp is out of date)
"""
import hashlib, re, sys

ASSETS = ("assets/site.css", "assets/site.js")


def stamp(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:10]


def stamped(page):
    for a in ASSETS:
        page = re.sub(rf'/{re.escape(a)}(\?v=[0-9a-f]*)?"', f'/{a}?v={stamp(a)}"', page)
    return page


if __name__ == "__main__":
    page = open("index.html").read()
    new = stamped(page)
    if new != page:
        open("index.html", "w").write(new)
        print("index.html: asset stamps updated")
    else:
        print("index.html: asset stamps already current")
    sys.exit(0)
