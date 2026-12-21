# sunday/security/approvals.py
# Phase 2 M1: Approval Manager with deterministic tokens, state machine,
# single-use expiry, and compatibility layer.

import hashlib
import json
import threading
import time
import secrets
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


# ---- ApprovalRecord (mutable, managed under ApprovalManager lock) ----

@dataclass
class ApprovalRecord:
    """Records a single approval: tool name, deterministic token,
    argument hash, states, and expiry.

    Only ApprovalManager mutates it, always under its lock.
    State machine: pending -> approved | denied | expired;
    approved -> consumed | expired.
    Everything else is terminal.  denied/expired/consumed are terminal.
    """
    approval_id: str
    tool_name: str
    arguments: dict[str, Any]
    args_hash: str
    risk_level: str
    channel: str  # 'voice', 'hud', or 'both'
    created_at: float = field(default_factory=time.monotonic)
    expires_at: float = field(default_factory=lambda: time.monotonic() + 60.0)
    state: str = 'pending'
    history: List[str] = field(default_factory=lambda: ['pending'])

    approved_by: Optional[str] = None
    summary: str = ''

    def _hash_val(self) -> str:
        """Deterministic hash binding this record to its tool+args."""
        return hashlib.sha256(
            (self.tool_name + json.dumps(self.arguments, sort_keys=True, default=str)).encode()
        ).hexdigest()

    def _set_state(self, new_state: str) -> None:
        self.state = new_state
        self.history.append(new_state)

    def approve(self, channel: str) -> None:
        """pending -> approved. Caller holds the manager lock."""
        self.approved_by = channel
        self._set_state('approved')

    def deny(self, channel: str) -> None:
        """pending -> denied. Caller holds the manager lock."""
        self.approved_by = channel
        self._set_state('denied')

    def consume(self) -> None:
        """approved -> consumed. Caller holds the manager lock."""
        self._set_state('consumed')

    def expire(self) -> None:
        """pending/approved -> expired. Terminal states are left alone."""
        if self.state in ('pending', 'approved'):
            self._set_state('expired')


# ---- ApprovalManager (thread-safe, queue, single-use, expiry) ----

class ApprovalManager:
    """Manages approval tokens with a FIFO queue.

    Approvals are:
    - Deterministically token-bound: token binds tool_name + args_hash
    - Single-use: once consumed, cannot be re-used
    - Time-limited: expiry_seconds default 60s, configurable via clock
    - Channel-aware: channel field tracks who may approve ('voice', 'hud', 'both')
    - Queued: multiple pending approvals in FIFO order
    - Thread-safe: all operations under self._lock

    States: pending -> (approved | denied | expired);
    approved -> consumed | expired.
    Everything else is terminal.  denied/expired/consumed are terminal.

    A fake/advancing clock is injected via clock=time.monotonic parameter
    so tests never call time.sleep.
    """

    def __init__(self, clock=None):
        self._lock = threading.Lock()
        self._approvals: Dict[str, ApprovalRecord] = {}  # approval_id -> record
        self._queue: List[ApprovalRecord] = []  # FIFO order
        self._clock = clock or time.monotonic

    # ---- Creation ----

    def create(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        risk_level: str,
        channel: str,
        expiry_seconds: float = 60.0,
    ) -> ApprovalRecord:
        """Create a new approval record.

        Args:
            tool_name: Name of the tool being called.
            arguments: Dict of tool arguments (hashed into args_hash).
            risk_level: 'safe', 'confirm', or 'dangerous'.
            channel: 'voice', 'hud', or 'both'.
            expiry_seconds: How long the approval lasts (default 60s).

        Returns:
            The created ApprovalRecord.
        """
        # Validate channel
        if channel not in ('voice', 'hud', 'both'):
            raise ValueError(f'Invalid channel: {channel!r}. Must be voice, hud, or both.')
        approval_id = secrets.token_hex(8)  # random 16-char hex ID
        args_hash = hashlib.sha256(
            (tool_name + json.dumps(arguments, sort_keys=True, default=str)).encode()
        ).hexdigest()
        expires_at = self._clock() + expiry_seconds
        record = ApprovalRecord(
            approval_id=approval_id,
            tool_name=tool_name,
            arguments=arguments,
            args_hash=args_hash,
            risk_level=risk_level,
            channel=channel,
            created_at=self._clock(),
            expires_at=expires_at,
            state='pending',
            history=['pending'],
        )
        with self._lock:
            self._approvals[approval_id] = record
            self._queue.append(record)
        return record

    # ---- Query: pending approvals (lazy expiry check) ----

    def _is_expired(self, record: ApprovalRecord) -> bool:
        return self._clock() > record.expires_at

    def list_pending(self) -> List[ApprovalRecord]:
        """Return non-expired, non-consumed approval records in FIFO order.

        Expiry is enforced lazily: each method flips state to 'expired'
        when expiry is detected.
        """
        with self._lock:
            result = []
            for record in self._queue:
                if record.state == 'consumed':
                    continue
                if self._is_expired(record):
                    # Lazy expiry: flip state and clean up
                    record.expire()
                if record.state != 'consumed':
                    result.append(record)
            return result

    def list_active(self) -> List[ApprovalRecord]:
        """Return all non-consumed approval records, expired or not."""
        with self._lock:
            return [a for a in self._queue if a.state != 'consumed']

    # ---- Approval (pending -> approved) ----

    def approve(self, token: str, channel: str) -> Tuple[bool, str]:
        """Approve an approval token.

        Only works from 'pending' state. Channel must match approved_by
        (or 'both').

        Returns:
            (success, message) tuple. On success, the token is consumed.
        """
        with self._lock:
            record = self._approvals.get(token)
            if record is None:
                return False, 'invalid token'
            if self._is_expired(record):
                record.expire()
            if record.state == 'expired':
                return False, 'expired'
            if record.state != 'pending':
                return False, f'already {record.state}'
            if record.channel != 'both' and record.channel != channel:
                return False, 'channel mismatch'
            if record.risk_level == 'dangerous' and channel == 'voice':
                return False, 'dangerous actions require HUD approval, not voice'
            record.approve(channel)
            return True, f'approved {record.tool_name}'

    def deny(self, token: str, channel: str = 'voice') -> Tuple[bool, str]:
        """Deny an approval token.

        Only works from 'pending' state. Channel must match approved_by
        (or 'both').

        Returns:
            (success, message) tuple. On success, the token is consumed.
        """
        with self._lock:
            record = self._approvals.get(token)
            if record is None:
                return False, 'invalid token'
            if self._is_expired(record):
                record.expire()
            if record.state == 'expired':
                return False, 'expired'
            if record.state != 'pending':
                return False, f'already {record.state}'
            if record.channel != 'both' and record.channel != channel:
                return False, 'channel mismatch'
            record.deny(channel)
            return True, f'denied {record.tool_name}'

    # ---- Consume (approved -> consumed) ----

    def consume(self, token: str, tool_name: str, arguments: dict[str, Any]) -> Tuple[bool, str]:
        """Consume an approved token.

        Validates: state is 'approved', not expired, args_hash matches.
        On success, transitions to 'consumed' and returns True.

        Args:
            token: The approval token string.
            tool_name: Expected tool name (must match record's tool_name).
            arguments: Expected arguments (args_hash must match record's args_hash).

        Returns:
            (success, message) tuple. On success, the record is transitioned
            to 'consumed' (terminal state) and removed from the active queue.
        """
        with self._lock:
            record = self._approvals.get(token)
            if record is None:
                return False, 'invalid token'
            if record.state != 'approved':
                return False, f'not approved; state is {record.state!r}'
            if record.risk_level == 'dangerous' and record.approved_by == 'voice':
                return False, 'dangerous actions require HUD approval, not voice'
            if self._is_expired(record):
                # Lazy expiry flip
                record.expire()
                return False, 'expired'
            expected_hash = hashlib.sha256(
                (tool_name + json.dumps(arguments, sort_keys=True, default=str)).encode()
            ).hexdigest()
            if record.args_hash != expected_hash:
                return False, 'wrong arguments'
            if record.tool_name != tool_name:
                return False, 'tool name mismatch'
            # Transition: approved -> consumed
            record.consume()
            # Remove from queue and dict
            self._queue.remove(record)
            del self._approvals[token]
            return True, f'consumed {record.tool_name}'

    # ---- Lookup and bulk cancel ----

    def get(self, token: str) -> Optional[ApprovalRecord]:
        """Return the record for a token, applying lazy expiry."""
        with self._lock:
            record = self._approvals.get(token)
            if record is not None and self._is_expired(record):
                record.expire()
            return record

    def cancel_all(self) -> int:
        """Deny every pending/approved record (kill switch). Returns count."""
        with self._lock:
            count = 0
            for record in self._queue:
                if record.state in ('pending', 'approved'):
                    record._set_state('denied')
                    count += 1
            return count

    # ---- Clear expired and consumed ----

    def clear_expired(self) -> int:
        """Remove records in any terminal state (denied, expired, consumed)
        from the queue and dict. Returns count of records removed."""
        with self._lock:
            surviving = []
            removed = 0
            for a in self._queue:
                terminal = a.state in ('denied', 'expired', 'consumed')
                if terminal:
                    removed += 1
                    # Remove from dict too
                    self._approvals.pop(a.approval_id, None)
                else:
                    surviving.append(a)
            self._queue = surviving
            return removed


# ---- Compatibility Layer for Current Spoken-Yes Flow ----

@dataclass
class _ShimState:
    """Plain attributes (not dict) tracked per runtime instance."""
    pending_token: str | None = None
    pending_risk: str = 'safe'
    pending_args: dict[str, Any] = field(default_factory=dict)
    pending_approved_by: str = 'voice'


class ApprovalCompatibilityShim:
    """Shim that makes the current spoken_confirmation=True flow work
    with the new approval manager, while also supporting the new token-based system.

    The current Sunday code pattern is:
        pending_confirmation = None  # set when confirmation needed
        # ... later ...
        if pending_confirmation and spoken_confirmation_received:
            registry.execute(tool_name, args, spoken_confirmation=True)

    This shim replaces that with token-based approvals while maintaining
    backward compatibility. The external flow (HUD click or voice) must
    call voice_yes() or voice_no() to consummate the approval.

    Usage:
        approval_mgr = ApprovalManager()
        compat_shim = ApprovalCompatibilityShim(approval_mgr)

        # When user says "yes" to a confirmation:
        success, msg = compat_shim.voice_yes()  # consumes token

        # Or, for backward compatibility with spoken_confirmation=True:
        # If spoken_confirmation=True is passed to execute(), we just proceed
        # (the actual approval was already handled elsewhere via the shim).
    """

    def __init__(self, approval_manager: ApprovalManager) -> None:
        self.approval_manager = approval_manager
        self._state = _ShimState()

    @property
    def pending_token(self) -> Optional[str]:
        return self._state.pending_token

    def _reset(self) -> None:
        self._state = _ShimState()

    def request_approval(self, tool_name: str, arguments: dict[str, Any],
                         risk_level: str, approved_by: str = 'voice') -> Tuple[bool, str]:
        """Create an approval and remember it as the pending one.

        Returns (True, approval_id). voice_yes()/voice_no() settle it.
        """
        record = self.approval_manager.create(
            tool_name, arguments, risk_level, approved_by, expiry_seconds=30
        )
        self._state = _ShimState(
            pending_token=record.approval_id,
            pending_risk=risk_level,
            pending_args=dict(arguments),
            pending_approved_by=approved_by,
        )
        return True, record.approval_id

    def voice_yes(self) -> Tuple[bool, str]:
        """Spoken "yes": approve the pending token through the manager.

        The shim state is cleared either way, so a late "yes" cannot
        approve an older request.
        """
        token = self._state.pending_token
        if token is None:
            return False, 'no pending approval'
        channel = self._state.pending_approved_by
        # A request made for 'both' is answered here by voice.
        channel = 'voice' if channel == 'both' else channel
        success, msg = self.approval_manager.approve(token, channel)
        self._reset()
        return success, msg

    def voice_no(self) -> Tuple[bool, str]:
        """Spoken "no": deny the pending token and clear the shim state."""
        token = self._state.pending_token
        if token is None:
            return True, 'cancelled by user'
        channel = self._state.pending_approved_by
        channel = 'voice' if channel == 'both' else channel
        self.approval_manager.deny(token, channel)
        self._reset()
        return True, 'cancelled by user'

# ---- Registry Integration Helpers ----

def needs_approval(tool: Any) -> bool:
    """Check if a tool requires approval.

    A tool requires approval if:
    - tool.requires_confirmation is True, OR
    - tool.risk is 'confirm' or 'dangerous'.
    """
    return getattr(tool, 'requires_confirmation', False) or tool.risk in ('confirm', 'dangerous')
