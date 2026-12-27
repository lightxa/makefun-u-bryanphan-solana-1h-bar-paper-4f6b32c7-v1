"""Deterministic hourly paper strategy for agent-fun/bars-replay/v1.

Hello/batch/orders protocol via vendored SDK. Each bar scores every symbol on
multi-horizon trend and relative strength, sizes by inverse volatility under
the weight cap, scales gross exposure by market breadth, brakes on equity
drawdown, and rebalances only outside a dead-band after a short cooldown.
No clock, random, network, or files: same bars, same orders.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

HIST = {}
LAST_TRADE = {}
PEAK = [0]
SLIP_BPS = 500


def ema(vals, span):
    if not vals:
        return 0.0
    k = 2.0 / (span + 1.0)
    out = vals[0]
    for v in vals[1:]:
        out += k * (v - out)
    return out


def ret(vals, n):
    if len(vals) <= n or vals[-1 - n] <= 0:
        return 0.0
    return vals[-1] / vals[-1 - n] - 1.0


def vol(vals, n=14):
    rs = []
    for i in range(max(1, len(vals) - n), len(vals)):
        if vals[i - 1] > 0 and vals[i] > 0:
            rs.append(math.log(vals[i] / vals[i - 1]))
    if len(rs) < 3:
        return 0.01
    m = sum(rs) / len(rs)
    var = sum((r - m) ** 2 for r in rs) / len(rs)
    return max(0.0015, math.sqrt(var))


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def on_batch(state, batch):
    # Record this bar for every symbol present.
    for bar in batch.get("bars", []):
        sym = bar["symbol"]
        HIST.setdefault(sym, []).append(float(bar["c"]))
        if len(HIST[sym]) > 120:
            del HIST[sym][:-120]
    if state.warming_up or state.equity <= 0:
        return []
    seq = state.seq
    symbols = [s["symbol"] for s in state.hello["symbols"] if len(HIST.get(s["symbol"], [])) >= 4]
    if not symbols:
        return []
    PEAK[0] = max(PEAK[0], state.equity)
    dd = 1.0 - state.equity / PEAK[0] if PEAK[0] else 0.0

    feats = {}
    for sym in symbols:
        v = HIST[sym]
        fast, slow = ema(v[-30:], 6), ema(v[-40:], 18)
        trend = fast / slow - 1.0 if slow > 0 else 0.0
        r6, r12, r24 = ret(v, 6), ret(v, 12), ret(v, 24)
        hi = max(v[-24:])
        from_hi = v[-1] / hi - 1.0 if hi > 0 else 0.0
        feats[sym] = dict(trend=trend, r6=r6, r12=r12, r24=r24,
                          vol=vol(v), from_hi=from_hi,
                          above=1.0 if v[-1] > slow else 0.0)
    med12 = sorted(f["r12"] for f in feats.values())[len(feats) // 2]
    breadth = sum(f["above"] for f in feats.values()) / len(feats)
    pos12 = sum(1.0 for f in feats.values() if f["r12"] > 0) / len(feats)
    med_trend = sorted(f["trend"] for f in feats.values())[len(feats) // 2]

    for sym, f in feats.items():
        # Trend first, then momentum, relative strength, penalise deep pullback
        # from the 24h high and very high volatility. Units roughly % moves.
        f["score"] = (2.2 * f["trend"] + 0.55 * f["r6"] + 0.85 * f["r12"]
                      + 0.45 * f["r24"] + 0.9 * (f["r12"] - med12)
                      + 0.35 * f["from_hi"] - 0.25 * max(0.0, f["vol"] - 0.012))

    # Gross exposure from breadth: fully invested in broad uptrends (needed to
    # beat buy-and-hold), mostly cash when the whole complex rolls over.
    gross = 0.02 + 0.58 * breadth + 0.38 * pos12 + clamp(7.0 * med_trend, -0.22, 0.18)
    if med_trend < -0.004:
        gross *= 0.55
    med24 = sorted(f["r24"] for f in feats.values())[len(feats) // 2]
    if med12 < -0.01 and med24 < -0.02:
        gross *= 0.55
    elif med12 > 0.01 and med24 > 0.02:
        gross = min(0.97, gross * 1.15)
    gross = clamp(gross, 0.04, 0.97)
    # Drawdown brake, graduated so a dip does not lock us out of a recovery.
    if dd > 0.025:
        gross *= clamp(1.0 - (dd - 0.025) * 7.0, 0.35, 1.0)

    ranked = sorted(symbols, key=lambda s: (-feats[s]["score"], s))
    # Keep names with a non-negative score; in a decent tape also keep the top
    # four even if marginally negative so exposure is actually deployed.
    keep = [s for s in ranked if feats[s]["score"] > 0.002]
    if breadth >= 0.55:
        for s in ranked[:4]:
            if s not in keep and feats[s]["score"] > -0.006:
                keep.append(s)
    keep = keep[:6]
    if not keep:
        keep = ranked[:2]
        gross = min(gross, 0.18)

    cap = min(0.24, state.hello["caps"]["max_weight_bps"] / 10000.0 - 0.01)
    raw = {}
    for s in keep:
        strength = 0.35 + max(0.0, feats[s]["score"]) * 18.0
        raw[s] = strength / (0.006 + feats[s]["vol"])
    total_raw = sum(raw.values()) or 1.0
    target = {s: min(cap, gross * raw[s] / total_raw) for s in keep}
    # Redistribute cap overflow once to uncapped names.
    overflow = gross - sum(target.values())
    if overflow > 0.005:
        room = [s for s in keep if target[s] < cap - 0.001]
        if room:
            add = overflow / len(room)
            for s in room:
                target[s] = min(cap, target[s] + add)

    equity = float(state.equity)
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    orders, cash_left = [], float(state.cash)
    max_orders = state.hello["caps"]["max_orders_per_bar"]

    # Sells first: exits and trims. Proceeds cannot fund same-bar buys.
    for sym in sorted(state.positions):
        held = state.positions[sym]
        cur = state.value(sym, held.qty) / equity if equity else 0.0
        tgt = target.get(sym, 0.0)
        diff = cur - tgt
        urgent = tgt < cur * 0.5 or (tgt == 0.0 and feats.get(sym, {}).get("score", -1) < -0.01)
        if diff < 0.04 and tgt >= cur * 0.5 and not (tgt == 0.0 and cur > 0.01):
            continue
        if seq - LAST_TRADE.get(sym, -99) < 6 and not urgent and diff < 0.09:
            continue
        frac = clamp(diff / cur, 0.0, 1.0) if cur > 0 else 0.0
        qty = int(held.qty * frac)
        if qty <= 0 or state.value(sym, qty) < min_notional:
            if tgt == 0.0 and qty > 0:
                qty = held.qty
            else:
                continue
        orders.append({"side": "sell", "symbol": sym, "qty": qty,
                       "max_slippage_bps": SLIP_BPS})
        LAST_TRADE[sym] = seq

    # Buys: only meaningful gaps, respecting cash, cap room and cooldown.
    for sym in ranked:
        if len(orders) >= max_orders or sym not in target:
            continue
        held = state.positions.get(sym)
        cur = state.value(sym, held.qty) / equity if held else 0.0
        gap = target[sym] - cur
        if gap < 0.045:
            continue
        if seq - LAST_TRADE.get(sym, -99) < 6 and gap < 0.12:
            continue
        spend = min(gap * equity, cash_left * 0.995, float(state.weight_room(sym)))
        if spend < max(min_notional, equity * 0.015):
            continue
        orders.append({"side": "buy", "symbol": sym,
                       "notional_quote_units": int(spend),
                       "max_slippage_bps": SLIP_BPS})
        cash_left -= spend
        LAST_TRADE[sym] = seq
    return orders[:max_orders]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
