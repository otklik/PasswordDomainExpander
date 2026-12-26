import io
import unittest

from core import DomainRule, parse_origin
from workspace import Analysis, additions, master, read_table, write_table


def sample():
    first = 'name,url,username,password,note\nA,https://a.test,u,p,"one\ntwo"\n'
    second = 'name;url;login;password;notes\nA;https://a.test;u;p;"one\ntwo"\n'
    return read_table(io.StringIO(first), "A")[1] + read_table(io.StringIO(second), "B")[1]


class WorkspaceTests(unittest.TestCase):
    def test_duplicates(self):
        rows = sample()
        a = Analysis(rows)
        self.assertEqual(a.extra, {rows[1]})
        self.assertEqual(a.sources[rows[0].key], {"A", "B"})
        rows[1].data["note"] = "different"
        self.assertFalse(Analysis(rows).extra)
        rows[1].data["password"] = "q"
        self.assertEqual(Analysis(rows).conflicts, {rows[0].account})

    def test_roundtrip(self):
        rows = sample()
        rows[0].data["other"] = 'a,"b"'
        fmt = read_table(io.StringIO("url;login;password;notes;name;other\n"), "X")[0]
        for profile in (fmt, master(rows)):
            out = io.StringIO(newline="")
            write_table(out, rows, profile)
            out.seek(0)
            loaded, result = read_table(out, "C")
            self.assertEqual(loaded, profile)
            self.assertTrue(result[0].data == rows[0].data)

    def test_overlap(self):
        rules = [DomainRule("AB", ["a.test", "b.test"]), DomainRule("BC", ["b.test", "c.test"])]
        rows = sample()
        new = list(additions(rows, rules))
        self.assertEqual({r.origin for r in new}, {"https://b.test", "https://c.test"})
        self.assertFalse(list(additions(rows + new, rules)))
        self.assertEqual(len(list(additions([new[-1]], rules))), 2)

    def test_invalid(self):
        self.assertIsNone(parse_origin("https://["))
        for bad in ("url,login\n", "url,login,password\na,b\n", "url,login,username,password\n"):
            with self.assertRaises(ValueError):
                read_table(io.StringIO(bad), "A")
