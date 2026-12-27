//! Replays games and emits positions. The rules match study/sample.js.
//!
//! stdin: one game per line, tab separated:
//!   event site white black whiteTitle blackTitle wr br day termination result movetext
//! `replay snapshots` writes the rows of study/sample.js as TSV.
//! `replay records` writes fixed 64-byte little-endian records (see study/census.py).
use sha2::{Digest, Sha256};
use shakmaty::{fen::Fen, san::San, Chess, Color, EnPassantMode, Position, Role};
use std::io::{self, BufRead, BufWriter, Write};

struct Snap {
    ply: u16,
    clock: [u32; 2],
    age: u16,
    promo: bool,
    phase: usize,
    capture: i32,
    pos: Chess,
}

fn digest(text: &str) -> [u8; 8] {
    Sha256::digest(text.as_bytes())[..8].try_into().unwrap()
}

fn hex(d: [u8; 8]) -> String {
    d.iter().map(|b| format!("{b:02x}")).collect()
}

fn mix(mut z: u64) -> u64 {
    z = z.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

fn pieces(pos: &Chess) -> usize {
    let b = pos.board();
    (b.occupied() & !b.pawns() & !b.kings()).count()
}

fn stage(n: usize) -> usize {
    if n >= 10 { 0 } else if n >= 5 { 1 } else { 2 }
}

/// Keep one position in this many. Depends only on ply and stage.
fn thinning(ply: u16, phase: usize) -> u64 {
    match (ply, phase) {
        (35..=60, 1) => 6,
        (35..=60, _) => 2,
        (31..=80, _) => 8,
        _ => 0,
    }
}

/// "12. Nf3!? { ... [%clk 0:03:00] ... } " -> (number, black, san, seconds, rest)
fn next<'a>(s: &'a str) -> Option<(u32, bool, &'a str, u32, &'a str)> {
    let dot = s.find('.')?;
    let number = s[..dot].parse().ok()?;
    let mut rest = &s[dot + 1..];
    let black = rest.starts_with("..");
    if black { rest = &rest[2..]; }
    rest = rest.strip_prefix(' ')?;
    let end = rest.find([' ', '{'])?;
    let san = &rest[..end];
    rest = rest[end..].trim_start().strip_prefix('{')?;
    let close = rest.find('}')?;
    let comment = &rest[..close];
    let clk = &comment[comment.find("[%clk ")? + 6..];
    let clk = &clk[..clk.find(']')?];
    let mut t = clk.split(':');
    let (h, m, sec) = (t.next()?, t.next()?, t.next()?);
    if t.next().is_some() || m.len() != 2 || sec.len() != 2 { return None; }
    let seconds = h.parse::<u32>().ok()? * 3600 + m.parse::<u32>().ok()? * 60 + sec.parse::<u32>().ok()?;
    let rest = rest[close + 1..].strip_prefix(' ')?;
    (!san.is_empty()).then_some((number, black, san, seconds, rest))
}

struct Game<'a> {
    id: [u8; 8], white: [u8; 8], black: [u8; 8],
    day: u8, wr: i16, br: i16, rapid: bool, flag: bool, result: &'a str,
}

fn replay(line: &str, records: bool, out: &mut impl Write) -> Result<(), &'static str> {
    let f: Vec<&str> = line.split('\t').collect();
    let [event, site, white, black, wt, bt, wr, br, day, termination, result, moves] = f[..] else { return Err("format") };
    let rapid = event.starts_with("Rated Rapid ");
    if !rapid && !event.starts_with("Rated Blitz ") { return Err("speed"); }
    if site.is_empty() || white.is_empty() || black.is_empty() || white == black || wt == "BOT" || bt == "BOT" { return Err("setup"); }
    let (wr, br): (i16, i16) = (wr.parse().unwrap_or(0), br.parse().unwrap_or(0));
    if !(1000..2500).contains(&wr) || !(1000..2500).contains(&br) { return Err("rating"); }
    if !["1-0", "0-1", "1/2-1/2"].contains(&result) || !["Normal", "Time forfeit"].contains(&termination) { return Err("termination"); }
    if !moves.strip_suffix(result).is_some_and(|m| m.ends_with(' ')) { return Err("format"); }

    let g = Game { id: digest(site), white: digest(&white.to_lowercase()), black: digest(&black.to_lowercase()),
        day: day.parse().map_err(|_| "format")?, wr, br, rapid, flag: termination == "Time forfeit", result };
    let mut state = u32::from_be_bytes(g.id[..4].try_into().unwrap()).max(1);
    let key = u64::from_be_bytes(g.id);
    let mut pos = Chess::default();
    let (mut ply, mut age, mut promo) = (0u16, 0u16, false);
    let (mut clock, mut seen) = ([0u32; 2], [0u32; 3]);
    let mut slots: [Option<Snap>; 3] = [None, None, None];
    let mut thinned: Vec<Snap> = Vec::new();
    let mut rest = moves;
    while let Some((number, is_black, san, seconds, tail)) = next(rest) {
        if number != pos.fullmoves().get() || is_black != (ply % 2 == 1) { return Err("format"); }
        let san: San = san.trim_end_matches(['?', '!']).parse().map_err(|_| "illegal")?;
        let mv = san.to_move(&pos).map_err(|_| "illegal")?;
        let fresh = mv.is_capture() || mv.is_promotion();
        promo |= mv.is_promotion();
        age = if fresh { 0 } else { age + 1 };
        clock[(ply % 2) as usize] = seconds;
        let to = mv.to();
        pos.play_unchecked(&mv);
        ply += 1;
        rest = tail;
        if ply < 10 || rest == result { continue; }
        let phase = stage(pieces(&pos));
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        seen[phase] += 1;
        let snap = |pos: &Chess| Snap { ply, clock, age, promo, phase, capture: if fresh { to as i32 } else { -1 }, pos: pos.clone() };
        if state as f64 / 4294967296.0 * (seen[phase] as f64) < 1.0 { slots[phase] = Some(snap(&pos)); }
        if records {
            let k = thinning(ply, phase);
            if k > 0 && age > 0 && !pos.is_check() && mix(key ^ (ply as u64) << 48) % k == 0 { thinned.push(snap(&pos)); }
        }
    }
    if rest != result { return Err("format"); }
    if slots.iter().all(Option::is_none) { return Err("short"); }
    for s in slots.iter().flatten() {
        if records { record(&g, s, seen[s.phase], 0, out) } else { row(&g, s, seen[s.phase], out) }
    }
    for s in &thinned { record(&g, s, seen[s.phase], thinning(s.ply, s.phase) as u8, out); }
    Ok(())
}

fn row(g: &Game, s: &Snap, seen: u32, out: &mut impl Write) {
    let y = match g.result { "1-0" => "1", "0-1" => "0", _ => "0.5" };
    let fen = Fen::from_position(s.pos.clone(), EnPassantMode::Legal);
    writeln!(out, "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}",
        hex(g.id), hex(g.white), hex(g.black), g.day, g.wr, g.br, g.rapid as u8, g.flag as u8, y,
        s.ply, s.clock[0], s.clock[1], s.age, s.promo as u8, s.phase, s.capture, seen, fen).unwrap();
}

/// `keep` is 0 for the one-per-stage snapshot, otherwise the thinning divisor.
fn record(g: &Game, s: &Snap, seen: u32, keep: u8, out: &mut impl Write) {
    let mut b = [0u8; 64];
    b[0..8].copy_from_slice(&u64::from_be_bytes(g.id).to_le_bytes());
    b[8..16].copy_from_slice(&u64::from_be_bytes(g.white).to_le_bytes());
    b[16..24].copy_from_slice(&u64::from_be_bytes(g.black).to_le_bytes());
    b[24..28].copy_from_slice(&s.clock[0].to_le_bytes());
    b[28..32].copy_from_slice(&s.clock[1].to_le_bytes());
    b[32..34].copy_from_slice(&g.wr.to_le_bytes());
    b[34..36].copy_from_slice(&g.br.to_le_bytes());
    b[36..38].copy_from_slice(&s.ply.to_le_bytes());
    b[38..40].copy_from_slice(&s.age.to_le_bytes());
    b[40..42].copy_from_slice(&(seen as u16).to_le_bytes());
    b[42] = g.day;
    b[43] = match g.result { "1-0" => 2, "0-1" => 0, _ => 1 };
    b[44] = g.rapid as u8;
    b[45] = g.flag as u8;
    b[46] = s.promo as u8;
    b[47] = s.phase as u8;
    b[48] = keep;
    b[49] = s.pos.is_check() as u8;
    let board = s.pos.board();
    b[50] = pieces(&s.pos) as u8;
    let side = |c: Color| (board.by_color(c) & !board.pawns() & !board.kings()).count() as u8;
    b[51] = side(Color::White).min(side(Color::Black));
    for (i, role) in [Role::Pawn, Role::Knight, Role::Bishop, Role::Rook, Role::Queen].into_iter().enumerate() {
        let set = board.by_role(role);
        b[52 + i] = ((set & board.white()).count() as i8 - (set & board.black()).count() as i8) as u8;
    }
    out.write_all(&b).unwrap();
}

fn main() {
    let records = match std::env::args().nth(1).as_deref() {
        Some("records") => true,
        Some("snapshots") => false,
        _ => panic!("usage: replay snapshots|records"),
    };
    let mut out = BufWriter::with_capacity(1 << 20, io::stdout().lock());
    let mut counts = std::collections::BTreeMap::<&str, u64>::new();
    for line in io::stdin().lock().lines() {
        let line = line.expect("utf-8 input");
        *counts.entry("total").or_default() += 1;
        *counts.entry(match replay(&line, records, &mut out) { Ok(()) => "accepted", Err(e) => e }).or_default() += 1;
    }
    out.flush().unwrap();
    let text: Vec<String> = counts.iter().map(|(k, v)| format!("\"{k}\": {v}")).collect();
    eprintln!("{{{}}}", text.join(", "));
}
