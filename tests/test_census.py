import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import zstandard as zstd
from scipy.stats import norm, t

from study import census, census_fetch
from study.census import RAW, balance, combine, solve_from, verdict
from study.census_fetch import COLUMNS, REPLAY, Sparse, renumber, replay


def line(**changes):
    clocks = " ".join(f"{i//2+1}.{'..' if i % 2 else ''} {san} {{ [%clk 0:0{3-(i>8)}:{59-i:02}] }}"
                      for i, san in enumerate("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 dxc6 O-O Qd6 d4 exd4 Qxd4 Qxd4".split()))
    row = dict(Event="Rated Blitz game", Site="https://lichess.org/abcdefgh", White="Ann", Black="Bob",
               WhiteTitle="", BlackTitle="", WhiteElo="1500", BlackElo="1600", UTCDate="7",
               Termination="Normal", Result="1-0", movetext=clocks + " 1-0")
    return "\t".join((row | changes)[c] for c in COLUMNS)


class CensusTest(unittest.TestCase):
    def test_balance_recovers_equal_strata(self):
        rng = np.random.default_rng(3)
        n = 6000
        rows = np.zeros(n, [("keep", "u1")])
        phase, strata = rng.integers(0, 3, n), rng.integers(35, 40, n)
        rows["keep"] = np.where(phase == 1, 6, 2)
        w = balance(rows, phase, strata, (0, 2))
        mass = [[w[(phase == p) & (strata == s)].sum() for s in range(35, 40)] for p in (0, 2)]
        np.testing.assert_allclose(mass[0], mass[1])
        self.assertTrue((balance(rows, phase, np.where(phase == 0, 35, 36), (0, 2)) == 0).all())

    def test_widest_interval_is_used(self):
        steady = combine([[1.], [1.], [1.]], [[.3]] * 3)
        self.assertAlmostEqual(steady["half"][0], norm.ppf(.975) * .3 / 3**.5)
        noisy = combine([[0.], [1.], [2.]], [[.01]] * 3)
        self.assertAlmostEqual(noisy["half"][0], t.ppf(.975, 2) / 3**.5)
        self.assertAlmostEqual(combine([[1.]] * 3, [[.01]] * 3, player=np.array([1.]))["half"][0], norm.ppf(.975))

    def test_a_refused_start_is_retried_but_never_accepted(self):
        with patch.object(census, "flex", side_effect=[ArithmeticError("early"), "fit"]) as flex:
            self.assertEqual(solve_from(0, 0, ["near", None]), "fit")
            self.assertEqual(flex.call_count, 2)
        with patch.object(census, "flex", side_effect=ArithmeticError("early")):
            with self.assertRaises(ArithmeticError):
                solve_from(0, 0, ["near", None])

    def test_verdicts(self):
        self.assertEqual(verdict(.5, .1, dict(a=.4), .25), "rises")
        self.assertEqual(verdict(.5, .1, dict(a=-.1), .25), "leans up")
        self.assertEqual(verdict(-.1, .05, dict(a=-.2), .25), "falls, small")
        self.assertEqual(verdict(.05, .1, {}, .25), "no material change")
        self.assertEqual(verdict(.2, .3, {}, .25), "unresolved")

    def test_sparse_file_refuses_missing_bytes(self):
        f = Sparse(100, [(90, b"0123456789")])
        f.seek(-4, 2)
        self.assertEqual(f.read(), b"6789")
        f.seek(0)
        with self.assertRaises(EOFError):
            f.read(1)

    def test_late_move_numbers(self):
        right = "1. d4 { [%clk 0:03:00] } 1... d6 { [%clk 0:03:00] } 2. Nf3 { [%clk 0:02:59] } 1-0"
        late = "0... d4 { [%clk 0:03:00] } 1. d6 { [%clk 0:03:00] } 1... Nf3 { [%clk 0:02:59] } 1-0"
        self.assertEqual(renumber(late), right)
        self.assertEqual(renumber(right), right)
        self.assertEqual(renumber("0... e4 1. e5 { } 1... Nf3 { } 1-0"), "0... e4 1. e5 { } 1... Nf3 { } 1-0")

    def test_changed_sources_are_refused(self):
        with TemporaryDirectory() as folder:
            sources = Path(folder) / "sources.json"
            with patch.object(census_fetch, "SOURCES", sources):
                census_fetch.check("a", "1", [5, "x"])  # nothing recorded yet
                sources.write_text('{"files": {"a": {"sha256": "1", "runs": [[5, "x"]]}}}')
                census_fetch.check("a", "1", [5, "x"])
                for bad in (("b", "1"), ("a", "2"), ("a", "1", [5, "y"])):
                    with self.assertRaises(ValueError):
                        census_fetch.check(*bad)

    def test_unusual_setups_lose_their_site(self):
        frame = lambda text: (lambda z: b"\0"*8 + len(z).to_bytes(4, "little") + z)(zstd.compress(text.encode()))
        game = '[Event "Rated Blitz game"]\n[Site "s"]\n{}[UTCDate "2026.06.01"]\n\n1. e4 1-0\n\n'
        text = game.format("") + game.format("") + game.format('[FEN "x"]\n') + game.format('[Variant "x"]\n') + game.format("")
        lines = census_fetch.pgn_lines(frame("\n" + text) + frame("\n"))
        self.assertEqual([x.split("\t")[1] for x in lines], ["s", "s", "", ""])

    @unittest.skipUnless(Path(REPLAY).exists(), "replayer not built")
    def test_replayer(self):
        rows, counts = replay([line()], "snapshots")
        self.assertEqual(counts, dict(total=1, accepted=1))
        fields = rows.decode().strip().split("\t")
        self.assertEqual(len(fields), 18)
        records = np.frombuffer(replay([line()], "records")[0], RAW)
        self.assertEqual((records["keep"][0], records["y2"][0], records["wr"][0]), (0, 2, 1500))
        # White has given a bishop for a knight.
        self.assertEqual((records["knight"][0], records["bishop"][0]), (1, -1))
        # The result changes only the outcome column.
        flipped = line(Result="0-1", movetext=line().split("\t")[-1].replace("1-0", "0-1"))
        other = np.frombuffer(replay([flipped], "records")[0], RAW)
        self.assertEqual(other["y2"][0], 0)
        same = [k for k in RAW.names if k not in ("y2", "pad")]
        self.assertTrue((other[same] == records[same]).all())
        for change, reason in ((dict(WhiteElo="900"), "rating"), (dict(BlackTitle="BOT"), "setup"),
                               (dict(Event="Rated Bullet game"), "speed"), (dict(Termination="Abandoned"), "termination"),
                               (dict(movetext=line().split("\t")[-1].replace("Bb5", "Bb6")), "illegal")):
            self.assertEqual(replay([line(**change)], "snapshots")[1], {"total": 1, reason: 1})


if __name__ == "__main__":
    unittest.main()
