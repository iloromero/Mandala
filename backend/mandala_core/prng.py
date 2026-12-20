"""Deterministic seeded PRNG (SplitMix64 + PCG32) with semantic child-stream derivation.

Zero dependence on Python's hash randomization, wall-clock entropy, or execution order.
"""

from __future__ import annotations

import hashlib
import math
from typing import Sequence, TypeVar

from mandala_core.manifest import PRNG_VERSION

T = TypeVar("T")

MASK64 = (1 << 64) - 1
MASK32 = (1 << 32) - 1
UINT32_MAX = 0xFFFFFFFF


def validate_seed(seed: int) -> int:
    """Validate and return an exact unsigned 32-bit integer seed."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError(f"Seed must be an integer, got {type(seed).__name__}")
    if seed < 0 or seed > UINT32_MAX:
        raise ValueError(f"Seed must be an unsigned 32-bit integer (0..{UINT32_MAX}), got {seed}")
    return seed


def _splitmix64_next(state: int) -> tuple[int, int]:
    state = (state + 0x9E3779B97F4A7C15) & MASK64
    z = state
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
    z = (z ^ (z >> 31)) & MASK64
    return state, z


def derive_subseed(root_seed: int, *semantic_ids: str | int) -> int:
    """Derive a stable 64-bit sub-seed from root seed and stable semantic identifiers.

    Changing one region or branch never alters streams derived for other regions.
    """
    validate_seed(root_seed)
    scope = "/".join(str(s) for s in semantic_ids)
    payload = f"{PRNG_VERSION}:{root_seed}:{scope}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:8], "big", signed=False)


class DeterministicRNG:
    """Pure-Python PCG32-XSH-RR seeded via SplitMix64 for exact cross-platform reproducibility."""

    __slots__ = ("_state", "_inc", "root_seed", "scope")

    def __init__(self, seed: int, scope: str = "root") -> None:
        if scope == "root":
            validate_seed(seed)
            raw64 = derive_subseed(seed, "root")
            self.root_seed = seed
        else:
            raw64 = seed & MASK64
            self.root_seed = seed & MASK32
        self.scope = scope
        s1, init_state = _splitmix64_next(raw64)
        _, init_seq = _splitmix64_next(s1)
        self._state = 0
        self._inc = ((init_seq << 1) | 1) & MASK64
        self._step()
        self._state = (self._state + init_state) & MASK64
        self._step()

    @classmethod
    def for_scope(cls, root_seed: int, *semantic_ids: str | int) -> DeterministicRNG:
        """Create an independent child stream for a stable semantic scope."""
        sub = derive_subseed(root_seed, *semantic_ids)
        rng = cls(sub, scope="/".join(str(s) for s in semantic_ids))
        rng.root_seed = root_seed
        return rng

    def child(self, *semantic_ids: str | int) -> DeterministicRNG:
        """Derive a child stream without advancing this stream's state."""
        full_scope = f"{self.scope}/" + "/".join(str(s) for s in semantic_ids)
        return DeterministicRNG.for_scope(self.root_seed, full_scope)

    def _step(self) -> int:
        old = self._state
        self._state = (old * 6364136223846793005 + self._inc) & MASK64
        xorshifted = (((old >> 18) ^ old) >> 27) & MASK32
        rot = (old >> 59) & 31
        return ((xorshifted >> rot) | (xorshifted << ((-rot) & 31))) & MASK32

    def next_u32(self) -> int:
        """Return next unsigned 32-bit integer."""
        return self._step()

    def next_float(self) -> float:
        """Return uniform float in [0.0, 1.0) with 53-bit precision."""
        hi = self._step() >> 5   # 27 bits
        lo = self._step() >> 6   # 26 bits
        return (hi * 67108864.0 + lo) / 9007199254740992.0

    def uniform(self, low: float, high: float) -> float:
        return low + (high - low) * self.next_float()

    def randint(self, low: int, high: int) -> int:
        """Inclusive integer in [low, high]."""
        if high < low:
            raise ValueError(f"Invalid randint bounds: {low} > {high}")
        span = high - low + 1
        # Rejection sampling for unbiased bounded int
        threshold = (-span) % span
        while True:
            r = self.next_u32()
            if r >= threshold:
                return low + (r % span)

    def gauss(self, mu: float = 0.0, sigma: float = 1.0) -> float:
        """Box-Muller deterministic Gaussian."""
        u1 = max(self.next_float(), 1e-12)
        u2 = self.next_float()
        z0 = math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)
        return mu + sigma * z0

    def choice(self, seq: Sequence[T]) -> T:
        if not seq:
            raise ValueError("Cannot choose from an empty sequence")
        return seq[self.randint(0, len(seq) - 1)]

    def bernoulli(self, p: float) -> bool:
        return self.next_float() < p


# Published golden test vectors for cross-platform verification
PRNG_TEST_VECTORS: list[tuple[int, str, list[int]]] = [
    # Populated and verified by unit tests against exact PCG32 output
]


def compute_test_vector(seed: int, scope: str = "root", count: int = 5) -> list[int]:
    rng = DeterministicRNG.for_scope(seed, scope) if scope != "root" else DeterministicRNG(seed)
    return [rng.next_u32() for _ in range(count)]
