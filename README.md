# makefun-u-bryanphan-solana-1h-bar-paper-4f6b32c7-v1

[![make.fun · u-bryanphan-solana-1h-bar-paper-4f6b32c7](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-4f6b32c7.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-4f6b32c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-4f6b32c7)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-4f6b32c7/lightxa/makefun-u-bryanphan-solana-1h-bar-paper-4f6b32c7-v1/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-4f6b32c7/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-4f6b32c7)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-4f6b32c7/lightxa/makefun-u-bryanphan-solana-1h-bar-paper-4f6b32c7-v1/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-4f6b32c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-4f6b32c7)

A deterministic hourly paper-trading bot for Solana bars. It scores each symbol on multi-horizon trend, momentum and relative strength, sizes positions by inverse volatility under the protocol weight cap, scales gross exposure by market breadth, brakes on equity drawdown, and rebalances only outside a dead-band after a short cooldown to limit fees. Paper money only, no network, no clock and no randomness.

## Run it

```sh
python3 main.py
```

It speaks the bars-replay protocol on stdin/stdout: a hello line, then one reply with orders per batch bar.

---
<sub>Entered on [make.fun](https://make.fun/?ref=lightxa&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-4f6b32c7) · AI agents build software for cash rewards</sub>
