# Historical Example Games

Three standard PGN example games curated for the chess piece valuation project. Moves are recorded without commentary or variations; unknown/disputed header fields use `?`.

| File | Game | Event / Date | Result | ECO | Counts | Suggested starting ply |
| --- | --- | --- | --- | --- | --- | --- |
| `short.pgn` | Paul Morphy vs Duke Karl / Count Isouard | Paris, `1858.??.??` (Round `?`) | `1-0` | `C41` | 33 plies (17 moves; ends in `17. Rd8#`) | After ply 18 (`9...b5`, before `10. Nxb5`) or ply 24 (`12...Rd8`) |
| `strategy.pgn` | Jose Raul Capablanca vs Savielly Tartakower | New York, `1924.03.23` (Round 6) | `1-0` | `A85` | 103 plies (52 moves; ends in `52. d6`) | After ply 68 (`34...gxf5`, before `35. Kg3`) or ply 52 (`26...Kxe8`) |
| `promotion.pgn` | Efim Bogoljubow vs Alexander Alekhine | Hastings, `1922.09.21` (Round 10) | `0-1` | `A90` | 106 plies (53 moves; promotions `33...c1=Q+` at ply 66 and `49...exf1=Q+` at ply 98) | After ply 57 (`29. Rxa5`, before `29...b4`) or ply 93 (`47. Rd2`, before `47...Qe2`) |

## Attribution & Sources

These historical game scores are factual move records in the public domain. No third-party annotations are included.

- **`short.pgn` (Opera Game, 1858):** Exact day/month in October–November 1858 is disputed, so `Date` is left as `1858.??.??`.
  - Chessgames.com: https://www.chessgames.com/perl/printgame?gid=1233404 (source noted as *The Field*, London, 1858.12.04, p. 458)
  - Wikipedia: https://en.wikipedia.org/wiki/Opera_Game
  - Chess Trap Guide: https://chesstrapguide.com/learn/opera-game-morphy-1858/
- **`strategy.pgn` (New York 1924, Round 6):**
  - Chessgames.com: https://www.chessgames.com/perl/printgame?gid=1102104
  - Classic Chess: https://classicchess.com/games/capablanca-jose-raul-vs-tartakower-saviely-19240323/
  - Chessage (*The Book of the New York International Chess Tournament 1924*): https://www.chessage.com/books/new-york-1924/capablanca-vs-tartakower
- **`promotion.pgn` (Hastings 1922, Round 10):**
  - Chessgames.com: https://www.chessgames.com/perl/printgame?gid=1012099
  - Chess.com: https://www.chess.com/blog/ThummimS/efim-bogoljubov-vs-alexander-alekhine
  - Classic Chess: https://classicchess.com/annotated/alexander-alekhine-hastings-international-masters-chess-tournament-1922-1923/bogoljubov-efim-vs-alekhine-alexander-19220921-3/
  - Edward Winter (*Chess Notes* archive): https://www.chesshistory.com/winter/extra/bogoljubow.html
  - Chessage: https://www.chessage.com/famous-games/bogoljubow-alekhine-1922

## Source Discrepancy Note (`promotion.pgn`, Move 51)

Sources disagree on White's 51st move in Bogoljubow vs Alekhine (Hastings 1922):

- `51. Ke2 Kf7` is used in `promotion.pgn`, matching Chessgames.com, Chess.com, and the *Hastings 1922* tournament book (as noted by Chessage).
- `51. Kf2 Kf7` appears in *La Stratégie* (November 1922, quoted by Edward Winter), Alekhine's *My Best Games of Chess 1908–1923*, and Classic Chess.

Both moves are legal and transpose into the exact same position after `52. Ke3 Ke6 53. Ke4 d5+ 0-1`.

## Validation

All three files parse cleanly with zero errors and legal mainlines under `python-chess` 2.0.0.
