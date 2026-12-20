# tests/test_approvals.py
# Phase 2 M1: ApprovalManager state machine, expiry, channels, concurrency,
# compatibility shim and needs_approval. Uses a fake clock, never time.sleep.
import threading

import pytest

from sunday.security.approvals import (
    ApprovalCompatibilityShim,
    ApprovalManager,
    needs_approval,
)


class FakeClock:
    def __init__(self, start=0.0):
        self._now = start

    def advance(self, seconds: float):
        self._now += seconds

    def __call__(self):
        return self._now


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def mgr(clock):
    return ApprovalManager(clock=clock)


@pytest.fixture
def rec(mgr):
    return mgr.create('calculator', {'x': 42}, 'confirm', 'voice')


# ---- Token validation ----

def test_unknown_token(mgr):
    ok, msg = mgr.approve('nonexistent', 'voice')
    assert not ok
    assert 'invalid token' in msg


def test_expired_state_set_by_list_pending(clock, mgr, rec):
    clock.advance(61)
    mgr.list_pending()
    assert rec.state == 'expired'


def test_expired_then_approve_fails(clock, mgr, rec):
    clock.advance(61)
    ok, msg = mgr.approve(rec.approval_id, 'voice')
    assert not ok
    assert 'expired' in msg
    assert rec.state == 'expired'


def test_not_expired_just_before_deadline(clock, mgr, rec):
    clock.advance(59)
    ok, _ = mgr.approve(rec.approval_id, 'voice')
    assert ok


# ---- Single use ----

def test_approve_twice_fails(mgr, rec):
    ok1, _ = mgr.approve(rec.approval_id, 'voice')
    ok2, msg2 = mgr.approve(rec.approval_id, 'voice')
    assert ok1
    assert not ok2
    assert 'already' in msg2


def test_consume_is_single_use(mgr, rec):
    mgr.approve(rec.approval_id, 'voice')
    ok1, _ = mgr.consume(rec.approval_id, 'calculator', {'x': 42})
    ok2, msg2 = mgr.consume(rec.approval_id, 'calculator', {'x': 42})
    assert ok1
    assert not ok2
    assert 'invalid token' in msg2


def test_consume_requires_approval(mgr, rec):
    ok, msg = mgr.consume(rec.approval_id, 'calculator', {'x': 42})
    assert not ok
    assert 'not approved' in msg


def test_consume_wrong_arguments(mgr, rec):
    mgr.approve(rec.approval_id, 'voice')
    ok, msg = mgr.consume(rec.approval_id, 'calculator', {'x': 43})
    assert not ok
    assert 'wrong arguments' in msg
    assert rec.state == 'approved'


def test_consume_wrong_tool(mgr, rec):
    mgr.approve(rec.approval_id, 'voice')
    ok, _ = mgr.consume(rec.approval_id, 'other_tool', {'x': 42})
    assert not ok


def test_consume_after_expiry(clock, mgr, rec):
    mgr.approve(rec.approval_id, 'voice')
    clock.advance(61)
    ok, msg = mgr.consume(rec.approval_id, 'calculator', {'x': 42})
    assert not ok
    assert msg == 'expired'


# ---- Denied ----

def test_denied_state(mgr, rec):
    ok, _ = mgr.deny(rec.approval_id, 'voice')
    assert ok
    assert rec.state == 'denied'


def test_denied_then_approve_fails(mgr, rec):
    mgr.deny(rec.approval_id, 'voice')
    ok, _ = mgr.approve(rec.approval_id, 'voice')
    assert not ok
    assert rec.state == 'denied'


def test_approved_then_deny_fails(mgr, rec):
    mgr.approve(rec.approval_id, 'voice')
    ok, _ = mgr.deny(rec.approval_id, 'voice')
    assert not ok
    assert rec.state == 'approved'


# ---- Channels ----

def test_channel_mismatch(mgr):
    rec = mgr.create('test', {'x': 1}, 'confirm', 'voice')
    ok, msg = mgr.approve(rec.approval_id, 'hud')
    assert not ok
    assert 'channel mismatch' in msg
    assert rec.state == 'pending'


def test_invalid_channel_rejected(mgr):
    with pytest.raises(ValueError):
        mgr.create('test', {}, 'confirm', 'telepathy')


@pytest.mark.parametrize('who', ['voice', 'hud'])
def test_both_channel_allows_either(mgr, who):
    rec = mgr.create('test', {'x': 1}, 'confirm', 'both')
    ok, _ = mgr.approve(rec.approval_id, who)
    assert ok


# ---- Tokens ----

def test_identical_requests_get_different_tokens(mgr):
    r1 = mgr.create('tool', {'x': 1}, 'confirm', 'voice')
    r2 = mgr.create('tool', {'x': 1}, 'confirm', 'voice')
    assert r1.approval_id != r2.approval_id
    assert r1.args_hash == r2.args_hash


# ---- Concurrency ----

def test_concurrent_approve_same_token(mgr):
    rec = mgr.create('test', {'x': 1}, 'confirm', 'voice')
    results = []

    def go():
        results.append(mgr.approve(rec.approval_id, 'voice')[0])

    threads = [threading.Thread(target=go) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(results) == 1


def test_concurrent_own_tokens(mgr):
    results = []

    def go(i):
        r = mgr.create('tool', {'i': i}, 'confirm', 'voice')
        results.append(mgr.approve(r.approval_id, 'voice')[0])

    threads = [threading.Thread(target=go, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(results) == 20


# ---- Queue ----

def test_clear_expired_removes_terminal_records(clock, mgr):
    a = mgr.create('t', {'n': 1}, 'confirm', 'voice')
    b = mgr.create('t', {'n': 2}, 'confirm', 'voice')
    mgr.deny(a.approval_id, 'voice')
    assert mgr.clear_expired() == 1
    assert mgr.approve(a.approval_id, 'voice')[1] == 'invalid token'
    assert mgr.approve(b.approval_id, 'voice')[0]


# ---- Shim ----

def test_shim_request_sets_pending(mgr):
    shim = ApprovalCompatibilityShim(mgr)
    ok, token = shim.request_approval('tool', {'x': 1}, 'confirm', 'voice')
    assert ok
    assert shim.pending_token == token


def test_shim_voice_yes_approves_and_clears(mgr):
    shim = ApprovalCompatibilityShim(mgr)
    _, token = shim.request_approval('tool', {'x': 1}, 'confirm', 'voice')
    ok, _ = shim.voice_yes()
    assert ok
    assert shim.pending_token is None
    assert mgr._approvals[token].state == 'approved'


def test_shim_voice_yes_without_pending(mgr):
    ok, msg = ApprovalCompatibilityShim(mgr).voice_yes()
    assert not ok
    assert 'no pending' in msg


def test_shim_voice_yes_after_expiry_fails(clock, mgr):
    shim = ApprovalCompatibilityShim(mgr)
    shim.request_approval('tool', {'x': 1}, 'confirm', 'voice')
    clock.advance(31)
    ok, msg = shim.voice_yes()
    assert not ok
    assert msg == 'expired'


def test_shim_voice_no_denies_and_clears(mgr):
    shim = ApprovalCompatibilityShim(mgr)
    _, token = shim.request_approval('tool', {'x': 1}, 'confirm', 'voice')
    ok, _ = shim.voice_no()
    assert ok
    assert shim.pending_token is None
    assert mgr._approvals[token].state == 'denied'


def test_shim_voice_yes_for_both_channel(mgr):
    shim = ApprovalCompatibilityShim(mgr)
    shim.request_approval('tool', {'x': 1}, 'confirm', 'both')
    ok, _ = shim.voice_yes()
    assert ok


# ---- needs_approval ----

class _Tool:
    def __init__(self, risk, requires_confirmation=False):
        self.risk = risk
        self.requires_confirmation = requires_confirmation


def test_needs_approval_by_risk():
    assert needs_approval(_Tool('confirm'))
    assert needs_approval(_Tool('dangerous'))
    assert not needs_approval(_Tool('safe'))


def test_needs_approval_by_flag():
    assert needs_approval(_Tool('safe', requires_confirmation=True))


# ---- Lifecycle ----

def test_full_lifecycle(mgr, rec):
    assert rec.state == 'pending'
    assert mgr.approve(rec.approval_id, 'voice')[0]
    assert rec.state == 'approved'
    assert mgr.consume(rec.approval_id, 'calculator', {'x': 42})[0]
    assert rec.state == 'consumed'
    assert rec.history == ['pending', 'approved', 'consumed']
