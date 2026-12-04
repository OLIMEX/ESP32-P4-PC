"""The editor's addresses as docs/PAGES.md, "The address", names them, against the routes of web/src/router.ts.

The router is the one place that says what an address opens (AGENTS.md, "The editor's address is its router"), and the
doc is where a person looks it up: every route's address is named there, a part that may be left out both with and
without it, and every address the section names is one a route opens. A route added or moved without its line in the
doc fails here, and so does a line for an address that is gone.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUTER = (ROOT / 'web/src/router.ts').read_text()
PAGES = (ROOT / 'docs/PAGES.md').read_text()
# The route that takes any other address to the overview: it names no address of its own.
CATCH_ALL = '/:pathMatch(.*)*'


def routes():
    """Every route's path as router.ts writes it, a part given by a template (`${...}`) as one word."""
    table = re.search(r'routes: \[(.*?)\n  \],', ROUTER, re.S)
    if not table:
        raise AssertionError('web/src/router.ts: the routes not found; update tests/test_editor_addresses.py to where they went')
    paths = re.findall(r'\{ path: (?:"([^"]+)"|`([^`]+)`)', table.group(1))
    return [re.sub(r'\$\{[^}]*\}', 'any', a or b) for a, b in paths]


def section():
    found = re.search(r'^### The address\n(.*?)(?=^#{2,3} )', PAGES, re.S | re.M)
    if not found:
        raise AssertionError('docs/PAGES.md: the section "The address" not found')
    return found.group(1)


def segments(path):
    """A route's path in its parts: a word, or a parameter (None) with whether it may be left out and the words it takes
    where the route lists them."""
    out = []
    for part in path.strip('/').split('/') if path != '/' else []:
        param = re.fullmatch(r':(\w+)(?:\(([^)]*)\))?(\?)?', part)
        if param:
            words = set(param.group(2).split('|')) if param.group(2) and re.fullmatch(r'[\w|-]+', param.group(2)) else None
            out.append((None, bool(param.group(3)), words))
        else:
            out.append((part, False, None))
    return out


def forms(path):
    """The addresses a route opens as the doc writes them: `#/screens/<...>`, and an optional part left out too."""
    parts = segments(path)
    optional = [i for i, (_, maybe, _) in enumerate(parts) if maybe]
    shown = []
    for drop in ([], *([[i] for i in optional])):
        words = [word if word is not None else '<' for i, (word, _, _) in enumerate(parts) if i not in drop]
        shown.append('#/' + '/'.join(words))
    return shown


def named(text):
    """The addresses a text names in backticks: `#/...`, up to a query (`<inbox id>` may hold a space)."""
    return re.findall(r"`(#/[^`?]*)", text)


def opens(path, address):
    """Whether the route opens the address the doc names (`<...>` standing for any value of a part)."""
    parts = re.findall(r'<[^>]*>|[^/]+', address[2:])
    wanted = segments(path)
    for drop in [None, *[i for i, (_, maybe, _) in enumerate(wanted) if maybe]]:
        kept = [p for i, p in enumerate(wanted) if i != drop]
        if len(kept) == len(parts) and all(
                (part.startswith('<') if word is None and not (words and part in words) else part == word or (words and part in words))
                for (word, _, words), part in zip(kept, parts)):
            return True
    return False


class Addresses(unittest.TestCase):
    def test_the_router_has_routes(self):
        paths = routes()
        self.assertIn('/', paths)
        self.assertIn(CATCH_ALL, paths)
        self.assertGreater(len(paths), 8)

    def test_every_route_is_named_in_the_doc(self):
        text = section()
        doc = [re.sub(r'<[^>]*>', '<', address) for address in named(text)]
        missing = [(path, address) for path in routes() if path != CATCH_ALL for address in forms(path) if address not in doc]
        self.assertEqual(missing, [], 'docs/PAGES.md "The address" does not name these routes of web/src/router.ts')
        self.assertIn('any other address opens the overview', text)

    def test_every_address_the_doc_names_is_a_route(self):
        paths = [path for path in routes() if path != CATCH_ALL]
        gone = [address for address in named(section()) if not any(opens(path, address) for path in paths)]
        self.assertEqual(gone, [], 'docs/PAGES.md "The address" names addresses no route of web/src/router.ts opens')


if __name__ == '__main__':
    unittest.main()
