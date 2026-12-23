#!/usr/bin/env python3
"""Independent assert-based audit of raw Lichess PGNs vs sample and features TSVs."""

import argparse
import gzip
import hashlib
import random
import re
import struct
from pathlib import Path

import chess
import zstandard

MATERIALS = ("pawn", "knight", "bishop", "rook", "queen")
ROLE_TO_PIECE = {
    "pawn": chess.PAWN,
    "knight": chess.KNIGHT,
    "bishop": chess.BISHOP,
    "rook": chess.ROOK,
    "queen": chess.QUEEN,
    "king": chess.KING,
}
FEATURE_NAMES = [
    *MATERIALS, "bishopPair", "rookPair", "outpost", "openFile", "halfOpenFile",
    "centralPawn", "isolated", "doubled", "passer", "passer5", "passer6", "passer7",
    "protectedPawn", "pawnGuard", "pinned", "kingZone", "kingCenter", "shield",
    "castle", "check",
    *(f"{r}Mobility" for r in MATERIALS[1:]),
    *(f"{r}{s}" for r in MATERIALS for s in ("Loose", "Chased", "Contact")),
]
SAMPLE_HEADER = "game white black day wr br rapid flag y ply wc bc age phase fen".split()
FEATURES_HEADER = [*SAMPLE_HEADER[:-1], "board", "smaller", "danger", *FEATURE_NAMES]
SCORE_MAP = {"1-0": "1", "1/2-1/2": "0.5", "0-1": "0"}

TAG_RE = re.compile(r'^\[(\w+) "([^"]*)"\]$', re.MULTILINE)
TURN_RE = re.compile(r"(\d+)\.(\.\.)? (\S+?)\s*\{[^{}]*?\[%clk (\d+):(\d\d):(\d\d)\][^{}]*\} ")
DARK_SQUARES = chess.SquareSet(chess.BB_DARK_SQUARES)
LIGHT_SQUARES = chess.SquareSet(chess.BB_LIGHT_SQUARES)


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
    text = b"".join(chunks).decode("latin1")
    records = text.split('\n[Event "')[1:-1]
    by_game: dict[str, str] = {}
    for rec in records:
        tags = rec.split("\n\n", 1)[0]
        m = re.search(r'^\[Site "([^"]*)"\]$', tags, re.MULTILINE)
        if m:
            gid = digest16(m.group(1))
            assert gid not in by_game, f"duplicate Site digest in raw: {gid}"
            by_game[gid] = rec
    return by_game


def replay_sample(record: str) -> tuple[list[str], list[list[str]]]:
    tags, moves = record.rstrip().split("\n\n")
    assert re.match(r"^Rated (Blitz|Rapid) ", tags), "unexpected speed"
    h = dict(TAG_RE.findall(tags))
    site, utc_date, white, black = h["Site"], h["UTCDate"], h["White"], h["Black"]
    term, result = h["Termination"], h["Result"]
    wr, br = int(h["WhiteElo"]), int(h["BlackElo"])
    assert white != black and "FEN" not in h and "Variant" not in h
    assert h.get("WhiteTitle") != "BOT" and h.get("BlackTitle") != "BOT"
    assert 1000 <= wr < 2500 and 1000 <= br < 2500
    assert result in SCORE_MAP and term in ("Normal", "Time forfeit")
    assert moves.endswith(" " + result)

    game_id = digest16(site)
    state = (int(game_id[:8], 16) or 1) & 0xFFFFFFFF
    board = chess.Board()
    slots: dict[int, list[str]] = {}
    seen = [0, 0, 0]
    clock = [0, 0]
    ply = age = end = 0
    while True:
        m = TURN_RE.match(moves, end)
        if not m:
            break
        end = m.end()
        assert int(m.group(1)) == board.fullmove_number, f"{game_id}: fullmove mismatch"
        assert bool(m.group(2)) == bool(ply % 2), f"{game_id}: ellipsis mismatch"
        san = re.sub(r"[?!]+$", "", m.group(3))
        move = board.parse_san(san)
        assert move in board.legal_moves, f"{game_id}: illegal move {san}"
        age = 0 if ("x" in san or move.promotion is not None) else age + 1
        clock[ply % 2] = int(m.group(4)) * 3600 + int(m.group(5)) * 60 + int(m.group(6))
        board.push(move)
        ply += 1
        if ply < 10 or end + len(result) == len(moves):
            continue
        non_pawns = board.occupied & ~board.pawns & ~board.kings
        phase = stage(non_pawns.bit_count())
        state ^= (state << 13) & 0xFFFFFFFF
        state ^= (state >> 17) & 0xFFFFFFFF
        state ^= (state << 5) & 0xFFFFFFFF
        seen[phase] += 1
        if (state / (1 << 32)) * seen[phase] < 1:
            slots[phase] = [
                str(ply), str(clock[0]), str(clock[1]), str(age), str(phase), board.fen()
            ]
    assert moves[end:] == result, f"{game_id}: trailing movetext"
    assert slots, f"{game_id}: no snapshots"
    info = [
        game_id, digest16(white.lower()), digest16(black.lower()),
        str(int(utc_date[-2:])), str(wr), str(br),
        "1" if tags.startswith("Rated Rapid") else "0",
        "1" if term == "Time forfeit" else "0",
        SCORE_MAP[result],
    ]
    rows = [info + slots[p] for p in sorted(slots)]
    return info, rows


def pawn_attacks_bb(color: chess.Color, pawns_bb: int) -> int:
    bb = 0
    for sq in chess.SquareSet(pawns_bb):
        bb |= chess.BB_PAWN_ATTACKS[color][sq]
    return bb


def compute_features(fen: str) -> tuple[str, int, int, list[int]]:
    board = chess.Board(fen)
    board_key = digest16(" ".join(fen.split(" ", 4)[:4]))
    sides = {}
    for color in (chess.WHITE, chess.BLACK):
        pawns = board.pieces(chess.PAWN, color)
        bishops = board.pieces(chess.BISHOP, color)
        rooks = board.pieces(chess.ROOK, color)
        knights = board.pieces(chess.KNIGHT, color)
        king = board.king(color)
        assert king is not None
        # Compute blockers (pinned pieces) against own king, matching chessops ctx().blockers
        blockers = 0
        own_occ = board.occupied_co[color]
        enemy_occ = board.occupied_co[not color]
        for s_role in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            for sniper in board.pieces(s_role, not color):
                ray = chess.between(king, sniper)
                if not ray:
                    continue
                is_diag = chess.square_file(king) != chess.square_file(sniper) and chess.square_rank(king) != chess.square_rank(sniper)
                if s_role == chess.BISHOP and not is_diag:
                    continue
                if s_role == chess.ROOK and is_diag:
                    continue
                between_occ = ray & board.occupied
                if between_occ.bit_count() == 1 and (between_occ & own_occ):
                    blockers |= between_occ
        sides[color] = {
            "pawns": pawns,
            "pawn_map": pawn_attacks_bb(color, int(pawns)),
            "king": king,
            "ring": chess.BB_KING_ATTACKS[king],
            "pins": blockers,
            "pair": bool(int(bishops) & int(DARK_SQUARES)) and bool(int(bishops) & int(LIGHT_SQUARES)),
            "bishop_count": len(bishops),
            "rook_count": len(rooks),
            "minors": int(knights) | int(bishops),
            "occ": own_occ,
            "enemy_occ": enemy_occ,
        }

    signed = {k: 0.0 for k in FEATURE_NAMES}
    danger = False
    for sq, piece in board.piece_map().items():
        color = piece.color
        enemy = not color
        role = chess.piece_name(piece.piece_type)
        us, them = sides[color], sides[enemy]
        f = chess.square_file(sq)
        r = chess.square_rank(sq)
        rank = r + 1 if color == chess.WHITE else 8 - r
        sign = 1.0 if color == chess.WHITE else -1.0
        terms: dict[str, float] = {}

        if piece.piece_type == chess.KING:
            terms["kingCenter"] = min(f, 7 - f, r, 7 - r)
            terms["shield"] = (us["ring"] & int(us["pawns"])).bit_count()
            if board.has_castling_rights(color):
                terms["castle"] = 1
            if board.turn == color and board.is_check():
                terms["check"] = 1
        else:
            terms[role] = 1
            targets = int(board.attacks(sq))
            file_bb = chess.BB_FILES[f]
            neighbors_bb = (chess.BB_FILES[f - 1] if f > 0 else 0) | (chess.BB_FILES[f + 1] if f < 7 else 0)
            front_bb = sum(chess.BB_RANKS[i] for i in range(r + 1, 8)) if color == chess.WHITE else sum(chess.BB_RANKS[i] for i in range(0, r))
            challenge = bool(int(them["pawns"]) & front_bb & neighbors_bb)
            if piece.piece_type == chess.PAWN:
                if 2 <= f <= 5:
                    terms["centralPawn"] = 1
                if not (int(us["pawns"]) & neighbors_bb):
                    terms["isolated"] = 1
                if int(us["pawns"]) & front_bb & file_bb:
                    terms["doubled"] = 1
                elif not challenge and not (int(them["pawns"]) & front_bb & file_bb):
                    terms["passer"] = 1
                    if rank >= 5:
                        terms[f"passer{rank}"] = 1
                if us["pawn_map"] & chess.BB_SQUARES[sq]:
                    terms["protectedPawn"] = 1
            else:
                terms[f"{role}Mobility"] = (targets & ~us["occ"] & ~them["pawn_map"]).bit_count()
                if us["pawn_map"] & chess.BB_SQUARES[sq]:
                    terms["pawnGuard"] = 1
                if piece.piece_type == chess.KNIGHT and 4 <= rank <= 6 and "pawnGuard" in terms and not challenge:
                    terms["outpost"] = 1
                if piece.piece_type == chess.BISHOP and us["pair"]:
                    terms["bishopPair"] = 1.0 / us["bishop_count"]
                if piece.piece_type == chess.ROOK:
                    if us["rook_count"] >= 2:
                        terms["rookPair"] = 1.0 / us["rook_count"]
                    if not (int(us["pawns"]) & file_bb):
                        terms["halfOpenFile" if (int(them["pawns"]) & file_bb) else "openFile"] = 1
            if us["pins"] & chess.BB_SQUARES[sq]:
                terms["pinned"] = 1
            hits = (targets & them["ring"]).bit_count()
            if hits:
                terms["kingZone"] = hits
            attackers = int(board.attackers(enemy, sq))
            if attackers:
                defenders = int(board.attackers(color, sq))
                loose = (
                    not defenders
                    or (piece.piece_type != chess.PAWN and bool(attackers & int(them["pawns"])))
                    or (piece.piece_type in (chess.ROOK, chess.QUEEN) and bool(attackers & them["minors"]))
                    or (piece.piece_type == chess.QUEEN and bool(attackers & board.rooks))
                )
                if loose:
                    danger = True
                    terms[f"{role}{'Loose' if board.turn == enemy else 'Chased'}"] = 1
                elif board.turn == enemy:
                    terms[f"{role}Contact"] = 1
        for k, v in terms.items():
            signed[k] += sign * v

    non_pawns = board.occupied & ~board.pawns & ~board.kings
    smaller = min(
        (non_pawns & board.occupied_co[chess.WHITE]).bit_count(),
        (non_pawns & board.occupied_co[chess.BLACK]).bit_count(),
    )
    return board_key, smaller, int(danger), [round(signed[k]) for k in FEATURE_NAMES]


def audit_block(block: str, sample_size: int, seed: int) -> None:
    raw_path = Path(f"data/raw/{block}.zst")
    sample_path = Path(f"data/sample/{block}.tsv.gz")
    feat_path = Path(f"data/features/{block}.tsv.gz")

    with gzip.open(sample_path, "rt", encoding="utf-8") as f:
        sample_lines = [line.rstrip("\n").split("\t") for line in f]
    with gzip.open(feat_path, "rt", encoding="utf-8") as f:
        feat_lines = [line.rstrip("\n").split("\t") for line in f]

    assert sample_lines[0] == SAMPLE_HEADER, f"bad sample header: {sample_lines[0]}"
    assert feat_lines[0] == FEATURES_HEADER, f"bad features header: {feat_lines[0]}"
    assert len(sample_lines) == len(feat_lines), "sample/features row count mismatch"

    sample_by_game: dict[str, list[list[str]]] = {}
    feat_by_key: dict[tuple[str, str], list[str]] = {}
    seen_game_phase: set[tuple[str, str]] = set()
    meta_by_game: dict[str, list[str]] = {}

    for srow, frow in zip(sample_lines[1:], feat_lines[1:]):
        assert len(srow) == len(SAMPLE_HEADER), f"bad sample width: {srow}"
        assert len(frow) == len(FEATURES_HEADER), f"bad features width: {frow}"
        assert srow[:-1] == frow[:len(SAMPLE_HEADER) - 1], f"prefix mismatch: {srow[0]}"
        gid, white, black = srow[0], srow[1], srow[2]
        assert white != black, f"self-play leakage: {gid}"
        wr, br = int(srow[4]), int(srow[5])
        assert 1000 <= wr < 2500 and 1000 <= br < 2500, f"rating out of bounds: {gid}"
        assert int(srow[9]) >= 10, f"ply < 10: {gid}"
        assert int(srow[10]) >= 0 and int(srow[11]) >= 0, f"negative clock: {gid}"
        assert int(srow[12]) >= 0, f"negative age: {gid}"
        gp = (gid, srow[13])
        assert gp not in seen_game_phase, f"duplicate (game, phase): {gp}"
        seen_game_phase.add(gp)
        if gid in meta_by_game:
            assert meta_by_game[gid] == srow[:9], f"conflicting metadata: {gid}"
        else:
            meta_by_game[gid] = srow[:9]
        sample_by_game.setdefault(gid, []).append(srow)
        feat_by_key[gp] = frow

    assert len(sample_by_game) >= sample_size, f"only {len(sample_by_game)} unique games"
    rng = random.Random(seed)
    chosen = sorted(rng.sample(sorted(sample_by_game), sample_size))
    raw_games = read_raw_games(raw_path)

    checked_rows = 0
    for gid in chosen:
        assert gid in raw_games, f"game missing from raw zst: {gid}"
        _, expected_rows = replay_sample(raw_games[gid])
        actual_rows = sorted(sample_by_game[gid], key=lambda r: int(r[13]))
        assert actual_rows == expected_rows, f"sample mismatch for {gid}:\n{actual_rows}\n!=\n{expected_rows}"

        for srow in actual_rows:
            fen = srow[14]
            board = chess.Board(fen)
            ply = int(srow[9])
            assert board.turn == (chess.WHITE if ply % 2 == 0 else chess.BLACK), f"{gid}: side mismatch"
            assert board.fullmove_number == (ply // 2) + 1, f"{gid}: fullmove mismatch"
            non_pawns = board.occupied & ~board.pawns & ~board.kings
            assert stage(non_pawns.bit_count()) == int(srow[13]), f"{gid}: phase mismatch"

            frow = feat_by_key[(gid, srow[13])]
            board_key, smaller, danger, values = compute_features(fen)
            # Re-verify material counts directly from board
            for i, role in enumerate(MATERIALS):
                pt = ROLE_TO_PIECE[role]
                diff = len(board.pieces(pt, chess.WHITE)) - len(board.pieces(pt, chess.BLACK))
                assert int(frow[17 + i]) == diff, f"{gid}: material {role} mismatch"
            assert frow[14] == board_key, f"{gid}: board key mismatch"
            assert int(frow[15]) == smaller, f"{gid}: smaller mismatch"
            assert int(frow[16]) == danger, f"{gid}: danger mismatch"
            actual_values = [int(x) for x in frow[17:]]
            if actual_values != values:
                diffs = [
                    (FEATURE_NAMES[i], actual_values[i], values[i])
                    for i in range(len(FEATURE_NAMES))
                    if actual_values[i] != values[i]
                ]
                raise AssertionError(f"{gid} phase={srow[13]} fen={fen} feature diffs={diffs}")
            checked_rows += 1

    print(
        f"OK block={block} total_games={len(sample_by_game)} total_rows={len(sample_lines) - 1} "
        f"audited_games={len(chosen)} audited_rows={checked_rows} seed={seed}"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("block", nargs="?", default="2025-01-00")
    parser.add_argument("--sample-size", type=int, default=120)
    parser.add_argument("--seed", type=int, default=20250100)
    args = parser.parse_args()
    assert args.sample_size >= 100, "sample-size must be >= 100"
    audit_block(args.block, args.sample_size, args.seed)


if __name__ == "__main__":
    main()
