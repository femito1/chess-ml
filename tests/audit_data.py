#!/usr/bin/env python3
"""Compact independent smoke audit of raw Lichess PGNs vs sample/features TSVs."""

import argparse, gzip, hashlib, io, random, struct
from pathlib import Path

import chess, chess.pgn, zstandard

MATERIALS = ("pawn", "knight", "bishop", "rook", "queen")
PIECE_TYPES = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
SAMPLE_HEADER = "game white black day wr br rapid flag y ply wc bc age promo phase captureSquare phasePlies fen".split()
SCORE_MAP = {"1-0": "1", "1/2-1/2": "0.5", "0-1": "0"}


def digest16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def stage(non_pawn_count: int) -> int:
    return 0 if non_pawn_count >= 10 else 1 if non_pawn_count >= 5 else 2


def read_raw_games(zst_path: Path) -> dict[str, str]:
    raw = zst_path.read_bytes()
    second = 12 + struct.unpack_from("<I", raw, 8)[0]
    dctx = zstandard.ZstdDecompressor()
    chunks = []
    for frame in (raw[12:second], raw[second + 12:]):
        with dctx.stream_reader(frame) as reader:
            chunks.append(reader.read())
    by_id: dict[str, str] = {}
    for rec in b"".join(chunks).decode("latin1").split('\n[Event "')[1:-1]:
        for line in rec.split("\n\n", 1)[0].splitlines():
            if line.startswith('[Site "') and line.endswith('"]'):
                by_id[digest16(line[7:-2])] = '[Event "' + rec
                break
    return by_id


def load_tsv(path: str) -> list[list[str]]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [line.rstrip("\n").split("\t") for line in f]


def check_game(pgn: str, rows: list[list[str]], feat_by_key: dict, feat_idx: dict) -> int:
    game = chess.pgn.read_game(io.StringIO(pgn))
    assert game is not None and not game.errors
    h, gid = game.headers, rows[0][0]
    assert digest16(h["Site"]) == gid and h["White"] != h["Black"]
    assert 1000 <= int(h["WhiteElo"]) < 2500 and 1000 <= int(h["BlackElo"]) < 2500
    meta = [
        gid, digest16(h["White"].lower()), digest16(h["Black"].lower()),
        str(int(h["UTCDate"][-2:])), str(int(h["WhiteElo"])), str(int(h["BlackElo"])),
        str(int(h["Event"].startswith("Rated Rapid "))),
        str(int(h["Termination"] == "Time forfeit")), SCORE_MAP[h["Result"]],
    ]

    by_ply, board, clock, age, ply = {}, game.board(), [0, 0], 0, 0
    for node in game.mainline():
        assert node.move in board.legal_moves
        reset = board.is_capture(node.move) or node.move.promotion is not None
        clk = node.clock()
        assert clk is not None
        clock[ply % 2] = round(clk)
        age = 0 if reset else age + 1
        board.push(node.move)
        ply += 1
        by_ply[ply] = (board.copy(), clock.copy(), age)

    durations = [0, 0, 0]
    for eligible in range(10, ply):
        board = by_ply[eligible][0]
        durations[stage((board.occupied & ~board.pawns & ~board.kings).bit_count())] += 1
    for srow in rows:
        p = int(srow[9])
        assert srow[:9] == meta and 10 <= p < ply and p in by_ply
        pos, clk, exp_age = by_ply[p]
        assert int(srow[10]) == clk[0] and int(srow[11]) == clk[1] and int(srow[12]) == exp_age
        assert bool(int(srow[13])) == any(m.promotion for m in pos.move_stack)
        assert stage((pos.occupied & ~pos.pawns & ~pos.kings).bit_count()) == int(srow[14])
        last = pos.peek().to_square if exp_age == 0 else -1
        assert int(srow[15]) == last
        assert int(srow[16]) == durations[int(srow[14])]
        assert pos.turn == (chess.WHITE if p % 2 == 0 else chess.BLACK) and pos.fen() == srow[17]
        frow = feat_by_key[(gid, srow[14])]
        assert frow[:17] == srow[:17]
        assert frow[feat_idx["board"]] == digest16(" ".join(srow[17].split(" ", 4)[:4]))
        for role, pt in zip(MATERIALS, PIECE_TYPES):
            assert int(frow[feat_idx[role]]) == len(pos.pieces(pt, chess.WHITE)) - len(pos.pieces(pt, chess.BLACK))
        pinned = sum(
            (1 if c == chess.WHITE else -1) for c in (chess.WHITE, chess.BLACK)
            for sq in chess.SquareSet(pos.occupied_co[c] & ~pos.kings) if pos.is_pinned(c, sq)
        )
        assert int(frow[feat_idx["pinned"]]) == pinned
        for role, pt in zip(MATERIALS, PIECE_TYPES):
            recapture = False
            if last >= 0 and pos.piece_type_at(last) == pt and pos.is_attacked_by(not pos.turn, last):
                attackers = pos.attackers(pos.turn, last)
                cheaper = {chess.PAWN: 0, chess.KNIGHT: 1, chess.BISHOP: 1, chess.ROOK: 2, chess.QUEEN: 3, chess.KING: 4}
                if all(cheaper[pos.piece_type_at(sq)] >= cheaper[pt] for sq in attackers):
                    recapture = any(move.to_square == last for move in pos.legal_moves)
            assert int(frow[feat_idx[role + "Recapture"]]) == (1 if pos.turn == chess.BLACK else -1) * recapture
    return len(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("block", nargs="?", default="2025-01-00")
    ap.add_argument("--sample-size", type=int, default=120)
    ap.add_argument("--seed", type=int, default=20250100)
    args = ap.parse_args()
    sample_lines, feat_lines = load_tsv(f"data/sample/{args.block}.tsv.gz"), load_tsv(f"data/features/{args.block}.tsv.gz")
    assert sample_lines[0] == SAMPLE_HEADER and len(sample_lines) == len(feat_lines)
    feat_idx = {name: i for i, name in enumerate(feat_lines[0])}
    sample_by_game, feat_by_key = {}, {}
    for srow, frow in zip(sample_lines[1:], feat_lines[1:]):
        gp = (srow[0], srow[14])
        assert gp not in feat_by_key, f"duplicate (game, phase): {gp}"
        sample_by_game.setdefault(srow[0], []).append(srow)
        feat_by_key[gp] = frow
    chosen = sorted(random.Random(args.seed).sample(sorted(sample_by_game), min(args.sample_size, len(sample_by_game))))
    raw = "replication" if args.block.startswith("2026-05-") else "raw"
    raw_games = read_raw_games(Path(f"data/{raw}/{args.block}.zst"))
    checked = sum(check_game(raw_games[gid], sample_by_game[gid], feat_by_key, feat_idx) for gid in chosen)
    print(f"OK block={args.block} games={len(chosen)} rows={checked} seed={args.seed}")


if __name__ == "__main__":
    main()
