// Three material bands without assuming which pieces are more valuable.
export function stage(count) {
  return count >= 10 ? 0 : count >= 5 ? 1 : 2
}

export function nonPawns(board) {
  return board.occupied.diff(board.pawn).diff(board.king)
}
