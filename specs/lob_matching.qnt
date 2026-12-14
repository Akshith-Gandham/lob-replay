module lob_matching {
  type Ord = { id: int, side: str, price: int, qty: int, trader: int }
  type Ev = { kind: str, id: int, id2: int, price: int, qty: int, t1: int, t2: int }
  type MS = { bk: List[Ord], q: int, evs: List[Ev], done: bool }
  type Agg = { id: int, side: str, price: int, trader: int, isMarket: bool, stp: str }

  var book: List[Ord]
  var prevBook: List[Ord]
  var last: List[Ev]
  var lastKind: str
  var lastOp: { id: int, side: str, price: int, qty: int, trader: int }
  var inQty: int
  var nextId: int
  var stp: str

  pure def opp(s: str): str = if (s == "buy") "sell" else "buy"

  pure def ev(k: str, id: int, id2: int, p: int, q: int, t1: int, t2: int): Ev =
    { kind: k, id: id, id2: id2, price: p, qty: q, t1: t1, t2: t2 }

  pure def priority(bk: List[Ord], side: str): List[Ord] = {
    val prices = if (side == "buy") [1, 2, 3] else [3, 2, 1]
    prices.foldl(List(), (acc, p) => acc.concat(bk.select(o => o.side == opp(side) and o.price == p)))
  }

  pure def without(bk: List[Ord], id: int): List[Ord] = bk.select(o => o.id != id)

  pure def reduceHead(bk: List[Ord], h: Ord, by: int): List[Ord] =
    bk.foldl(List(), (acc, o) => if (o.id != h.id) acc.append(o) else if (o.qty == by) acc else acc.append({ ...o, qty: o.qty - by }))

  pure def stepMatch(s: MS, a: Agg): MS = {
    if (s.done or s.q == 0) s
    else {
      val pl = priority(s.bk, a.side)
      if (pl.length() == 0) { ...s, done: true }
      else {
        val h = pl.head()
        val beyond = not(a.isMarket) and ((a.side == "buy" and h.price > a.price) or (a.side == "sell" and h.price < a.price))
        if (beyond) { ...s, done: true }
        else if (a.stp != "none" and h.trader == a.trader and a.trader != 0) {
          if (a.stp == "cancel_newest")
            { ...s, q: 0, done: true, evs: s.evs.append(ev("stp_cancel_aggressor", a.id, 0, 0, s.q, 0, 0)) }
          else if (a.stp == "cancel_oldest")
            { ...s, bk: s.bk.without(h.id), evs: s.evs.append(ev("stp_cancel_resting", h.id, 0, 0, h.qty, 0, 0)) }
          else
            { bk: s.bk.without(h.id), q: 0, done: true,
              evs: s.evs.append(ev("stp_cancel_resting", h.id, 0, 0, h.qty, 0, 0)).append(ev("stp_cancel_aggressor", a.id, 0, 0, s.q, 0, 0)) }
        } else {
          val f = if (s.q < h.qty) s.q else h.qty
          { bk: s.bk.reduceHead(h, f), q: s.q - f, done: false,
            evs: s.evs.append(ev("trade", a.id, h.id, h.price, f, a.trader, h.trader)) }
        }
      }
    }
  }

  pure def runMatch(bk: List[Ord], q: int, a: Agg): MS =
    range(0, 4).foldl({ bk: bk, q: q, evs: List(), done: false }, (s, _) => stepMatch(s, a))

  pure def canFullyFill(bk: List[Ord], a: Agg, q: int): bool = {
    val active = a.stp != "none" and a.trader != 0
    val r = priority(bk, a.side).foldl({ rem: q, res: 0 }, (st, o) =>
      if (st.res != 0) st
      else {
        val beyond = not(a.isMarket) and ((a.side == "buy" and o.price > a.price) or (a.side == "sell" and o.price < a.price))
        if (beyond) { ...st, res: 2 }
        else if (active and o.trader == a.trader) {
          if (a.stp != "cancel_oldest") { ...st, res: 2 } else st
        }
        else if (o.qty >= st.rem) { ...st, res: 1 }
        else { ...st, rem: st.rem - o.qty }
      })
    r.res == 1
  }

  pure def wouldTake(bk: List[Ord], side: str, price: int): bool = {
    val pl = priority(bk, side)
    pl.length() > 0 and (if (side == "buy") pl.head().price <= price else pl.head().price >= price)
  }

  pure def total(bk: List[Ord]): int = bk.foldl(0, (s, o) => s + o.qty)
  pure def sumKind(es: List[Ev], k: str): int = es.foldl(0, (s, e) => if (e.kind == k) s + e.qty else s)

  action init = {
    nondet m = Set("none", "cancel_newest", "cancel_oldest", "cancel_both").oneOf()
    all {
      stp' = m, book' = List(), prevBook' = List(), last' = List(),
      lastKind' = "none", inQty' = 0, nextId' = 1, lastOp' = { id: 0, side: "buy", price: 0, qty: 0, trader: 0 },
    }
  }

  action submit = {
    nondet side = Set("buy", "sell").oneOf()
    nondet kind = Set("gtc", "ioc", "fok", "post", "market").oneOf()
    nondet price = Set(1, 2, 3).oneOf()
    nondet qty = Set(1, 2, 3).oneOf()
    nondet trader = Set(0, 1, 2).oneOf()
    val id = nextId
    val isMarket = kind == "market"
    val p = if (isMarket) 0 else price
    val a: Agg = { id: id, side: side, price: p, trader: trader, isMarket: isMarket, stp: stp }
    val sub = ev("submit", id, 0, p, qty, 0, 0)
    val res =
      if (kind == "post" and wouldTake(book, side, price))
        { bk: book, evs: [ev("reject", id, 0, p, qty, 0, 0)] }
      else if (isMarket) {
        val m = runMatch(book, qty, a)
        { bk: m.bk, evs: [sub].concat(m.evs).concat(if (m.q > 0) [ev("expire_market", id, 0, 0, m.q, 0, 0)] else List()) }
      }
      else if (kind == "fok" and not(canFullyFill(book, a, qty)))
        { bk: book, evs: [sub, ev("expire_fok", id, 0, 0, qty, 0, 0)] }
      else {
        val m = runMatch(book, qty, a)
        if (m.q > 0 and (kind == "gtc" or kind == "post"))
          { bk: m.bk.append({ id: id, side: side, price: price, qty: m.q, trader: trader }),
            evs: [sub].concat(m.evs).append(ev("rest", id, 0, price, m.q, 0, 0)) }
        else
          { bk: m.bk, evs: [sub].concat(m.evs).concat(if (m.q > 0) [ev(if (kind == "fok") "expire_fok" else "expire_ioc", id, 0, 0, m.q, 0, 0)] else List()) }
      }
    all {
      book.length() < 3, nextId < 8,
      prevBook' = book, book' = res.bk, last' = res.evs, lastKind' = kind, inQty' = qty,
      nextId' = nextId + 1, stp' = stp, lastOp' = { id: id, side: side, price: price, qty: qty, trader: trader },
    }
  }

  action cancel = {
    nondet id = 1.to(nextId).oneOf()
    val hit = book.select(o => o.id == id)
    all {
      prevBook' = book, book' = book.without(id), inQty' = 0, lastKind' = "cancel",
      last' = if (hit.length() > 0) [ev("cancel", id, 0, 0, 0, 0, 0)] else [ev("cancel_reject", id, 0, 0, 0, 0, 0)],
      nextId' = nextId, stp' = stp, lastOp' = { id: id, side: "buy", price: 0, qty: 0, trader: 0 },
    }
  }

  action modify = all {
    book.length() > 0,
    nondet i = book.indices().oneOf()
    nondet nq = 1.to(book[i].qty).oneOf()
    all {
      prevBook' = book, book' = book.replaceAt(i, { ...book[i], qty: nq }), inQty' = 0, lastKind' = "modify",
      last' = [ev("modify_reduce", book[i].id, 0, 0, nq, 0, 0)], nextId' = nextId, stp' = stp,
      lastOp' = { id: book[i].id, side: "buy", price: 0, qty: nq, trader: 0 },
    }
  }

  action step = any { submit, cancel, modify }

  val isSubmit = Set("gtc", "ioc", "fok", "post", "market").contains(lastKind)

  val conservation: bool =
    not(isSubmit) or (
      inQty == sumKind(last, "trade") + sumKind(last, "rest") + sumKind(last, "expire_market") + sumKind(last, "expire_fok")
        + sumKind(last, "expire_ioc") + sumKind(last, "stp_cancel_aggressor") + sumKind(last, "reject")
      and total(book) == total(prevBook) - sumKind(last, "trade") - sumKind(last, "stp_cancel_resting") + sumKind(last, "rest")
    )

  val fokAllOrNothing: bool =
    lastKind != "fok" or sumKind(last, "trade") == 0 or sumKind(last, "trade") == inQty

  val noSelfTrade: bool =
    stp == "none" or last.foldl(true, (ok, e) => ok and (e.kind != "trade" or e.t1 == 0 or e.t1 != e.t2))

  val notCrossed: bool = {
    val bids = book.select(o => o.side == "buy")
    val asks = book.select(o => o.side == "sell")
    bids.foldl(true, (ok, b) => ok and asks.foldl(true, (ok2, a) => ok2 and b.price < a.price))
  }

  val wellFormed: bool =
    book.foldl(true, (ok, o) => ok and o.qty > 0 and book.select(x => x.id == o.id).length() == 1)

  val allInvariants: bool = conservation and fokAllOrNothing and noSelfTrade and notCrossed and wellFormed
}
