"""Track record logic with the chain mocked: commit before delivery, reuse within horizon, settle after."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import soroban, store, track


def test_commit_reuse_settle(monkeypatch):
    con = store.connect(tempfile.mktemp())
    clock = {"t": 1_000}
    commits, settles = [], []
    monkeypatch.setattr(soroban, "enabled", lambda: True)
    monkeypatch.setattr(soroban, "network_now", lambda: clock["t"])
    monkeypatch.setattr(soroban, "commit_signal", lambda a, c, h: commits.append((a, c, h)) or ("ctx", len(commits)))
    monkeypatch.setattr(soroban, "settle", lambda *a: settles.append(a) or ("stx", True))
    monkeypatch.setattr(track, "SIGNAL_HORIZON_SECONDS", 600)
    monkeypatch.setattr(track.signals, "get_signal", lambda s: {"direction": "UP", "price": 100.0, "reason": "r"})
    monkeypatch.setattr(track.signals, "get_price", lambda s: 110.0)

    a = track.get_or_create_signal(con, "BTC")
    b = track.get_or_create_signal(con, "BTC")            # same window: reused, not re-committed
    assert a["local_id"] == b["local_id"] and len(commits) == 1
    # the hash sent on-chain is exactly what settle will reveal
    assert commits[0][1] == soroban.commitment(1, a["entry"], bytes.fromhex(a["salt"]))

    assert track.settle_due(con) == []                    # too early
    clock["t"] += 601
    done = track.settle_due(con)
    assert len(done) == 1 and done[0][2] is True
    assert settles[0][0] == 1 and settles[0][4] == 110 * 10**8
    assert track.settle_due(con) == []                    # never twice

    c = track.get_or_create_signal(con, "BTC")            # new window: new signal
    assert c["local_id"] != a["local_id"] and len(commits) == 2
