import gc
import weakref
from typing import Any

import pytest
from pydantic import BaseModel

from ingeniamotion._weak_lru import weak_lru, weak_lru_property


class _Counter:
    """Object with weak_lru and weak_lru_property members that count computations."""

    def __init__(self, factor: int = 1) -> None:
        self.factor = factor
        self.calls = 0

    @weak_lru(maxsize=32)
    def compute(self, x: int) -> int:
        self.calls += 1
        return x * self.factor

    @weak_lru(maxsize=1)
    def bounded(self, x: int) -> int:
        self.calls += 1
        return x

    @weak_lru(maxsize=None)
    def unbounded(self, x: int) -> int:
        self.calls += 1
        return x

    @weak_lru_property()
    def prop(self) -> int:
        self.calls += 1
        return self.factor * 2

    @weak_lru_property(maxsize=0)
    def uncached_prop(self) -> int:
        self.calls += 1
        return self.calls


def test_weak_lru_caches_results_per_instance() -> None:
    """Repeated calls on one instance reuse its cached result."""
    counter = _Counter()
    assert counter.compute(5) == 5
    assert counter.compute(5) == 5
    assert counter.calls == 1


def test_weak_lru_cache_is_separate_per_instance() -> None:
    """Two instances compute independently, even with the same arguments."""
    first = _Counter(factor=10)
    second = _Counter(factor=20)

    assert first.compute(5) == 50
    assert second.compute(5) == 100
    assert first.compute(5) == 50
    assert second.compute(5) == 100

    assert first.calls == 1
    assert second.calls == 1


def test_weak_lru_reuses_cached_method_for_same_instance() -> None:
    """Accessing the method twice on one instance returns the same cache object."""
    counter = _Counter()
    assert counter.compute is counter.compute


def test_weak_lru_cache_clear_only_affects_one_instance() -> None:
    """cache_clear on one instance does not drop another instance's cache."""
    first = _Counter()
    second = _Counter()
    first.compute(2)
    second.compute(2)

    first.compute.cache_clear()
    first.compute(2)
    second.compute(2)

    assert first.calls == 2
    assert second.calls == 1


def test_weak_lru_respects_maxsize() -> None:
    """A bounded cache evicts older results and recomputes them."""
    counter = _Counter()
    counter.bounded(1)
    counter.bounded(2)
    counter.bounded(1)

    assert counter.calls == 3
    assert counter.bounded.cache_info().maxsize == 1
    assert counter.bounded.cache_info().currsize == 1


def test_weak_lru_maxsize_none_is_unbounded() -> None:
    """maxsize=None keeps every result for the instance."""
    counter = _Counter()
    for value in range(100):
        counter.unbounded(value)
    for value in range(100):
        counter.unbounded(value)

    assert counter.calls == 100
    assert counter.unbounded.cache_info().maxsize is None


def test_weak_lru_class_access_returns_plain_function() -> None:
    """Accessing the decorated method through the class returns an unbound callable."""
    counter = _Counter(factor=3)
    assert _Counter.compute(counter, 2) == 6
    assert counter.calls == 1


def test_weak_lru_uses_assigned_method_name() -> None:
    """The cache is keyed by the attribute name the method is assigned to."""

    def compute(self: Any, value: int) -> int:
        del self
        return value

    class Calculator:
        renamed_compute = weak_lru()(compute)

    calculator = Calculator()

    assert calculator.renamed_compute(5) == 5
    assert calculator.renamed_compute(5) == 5
    assert calculator.renamed_compute.cache_info().hits == 1


def test_weak_lru_does_not_cache_exceptions() -> None:
    """An exception raised by a weak_lru method is not cached."""

    class Flaky:
        def __init__(self) -> None:
            self.calls = 0

        @weak_lru()
        def value(self) -> int:
            self.calls += 1
            if self.calls == 1:
                raise ValueError("first call fails")
            return 7

    flaky = Flaky()

    with pytest.raises(ValueError):
        flaky.value()

    assert flaky.value() == 7
    assert flaky.calls == 2


def test_weak_lru_does_not_keep_instance_alive() -> None:
    """A weakly cached method does not keep its instance alive after use."""
    counter = _Counter()
    counter_ref = weakref.ref(counter)
    assert counter.compute(5) == 5

    del counter
    gc.collect()

    assert counter_ref() is None


def test_weak_lru_does_not_keep_instance_alive_through_cached_value() -> None:
    """A cached value that references its owner does not keep the owner alive."""

    class CachedValue:
        def __init__(self, owner: Any) -> None:
            self.owner = owner

    class Owner:
        @weak_lru()
        def cached_value(self) -> CachedValue:
            return CachedValue(self)

    owner = Owner()
    cached_value = owner.cached_value()

    owner_ref = weakref.ref(owner)
    cached_value_ref = weakref.ref(cached_value)

    del cached_value
    del owner
    gc.collect()

    assert owner_ref() is None
    assert cached_value_ref() is None


def test_weak_lru_method_is_accepted_by_pydantic_model() -> None:
    """A pydantic model may declare a weak_lru method without a schema error."""

    class Model(BaseModel):
        @weak_lru()
        def compute(self) -> int:
            return 1

    assert Model().compute() == 1


def test_weak_lru_property_caches_value_per_instance() -> None:
    """A weak_lru_property computes once per instance and reuses the value."""
    counter = _Counter(factor=10)
    assert counter.prop == 20
    assert counter.prop == 20
    assert counter.calls == 1


def test_weak_lru_property_is_separate_per_instance() -> None:
    """Each instance computes its own property value."""
    first = _Counter(factor=10)
    second = _Counter(factor=20)

    assert first.prop == 20
    assert second.prop == 40
    assert first.calls == 1
    assert second.calls == 1


def test_weak_lru_property_class_access_returns_property() -> None:
    """Accessing a weak_lru_property through the class returns the property object."""
    assert isinstance(_Counter.prop, property)


def test_weak_lru_property_rejects_assignment() -> None:
    """Assigning to a weak_lru_property raises AttributeError."""
    counter = _Counter()
    with pytest.raises(AttributeError):
        counter.prop = 5  # type: ignore[misc]


def test_weak_lru_property_maxsize_zero_disables_caching() -> None:
    """A weak_lru_property with maxsize=0 recomputes on every access."""
    counter = _Counter()
    assert counter.uncached_prop == 1
    assert counter.uncached_prop == 2
    assert counter.calls == 2


def test_weak_lru_property_does_not_cache_exceptions() -> None:
    """An exception raised by a weak_lru_property is not cached."""

    class Flaky:
        def __init__(self) -> None:
            self.calls = 0

        @weak_lru_property()
        def value(self) -> int:
            self.calls += 1
            if self.calls == 1:
                raise ValueError("first access fails")
            return 7

    flaky = Flaky()

    with pytest.raises(ValueError):
        _ = flaky.value

    assert flaky.value == 7
    assert flaky.calls == 2


def test_weak_lru_property_does_not_keep_instance_alive() -> None:
    """A weakly cached property does not keep its instance alive after use."""
    counter = _Counter()
    counter_ref = weakref.ref(counter)
    assert counter.prop == 2

    del counter
    gc.collect()

    assert counter_ref() is None


def test_weak_lru_property_is_accepted_by_pydantic_model() -> None:
    """A pydantic model may declare a weak_lru_property without a schema error."""

    class Model(BaseModel):
        @weak_lru_property()
        def value(self) -> int:
            return 3

    assert Model().value == 3
