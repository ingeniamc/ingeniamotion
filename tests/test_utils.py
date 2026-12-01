import gc
import weakref
from typing import Any

import pytest

from ingeniamotion._utils import map_exceptions, weak_lru, weak_lru_property
from ingeniamotion.exceptions import IMErrorQueueNotExistsError, IMStatusWordError


class ExpensiveCalculator:
    def __init__(self, factor):
        self.factor = factor
        self.calls = 0

    @weak_lru(maxsize=32)
    def compute(self, x):
        self.calls += 1
        return x * self.factor

    @weak_lru_property()
    def prop(self):
        self.calls += 1
        return self.factor * 2


def test_weak_lru_cache():
    """Test that the weak_lru decorator caches results for the same instance."""
    calc = ExpensiveCalculator(10)

    result1 = calc.compute(5)
    result2 = calc.compute(5)

    # The compute method is called only once
    assert calc.calls == 1

    assert result1 == 50
    assert result2 == 50


def test_weak_lru_cache_is_independent_per_instance() -> None:
    """Test that the weak_lru decorator creates independent caches for each instance."""
    first_calculator = ExpensiveCalculator(10)
    second_calculator = ExpensiveCalculator(20)

    assert first_calculator.compute(5) == 50
    assert second_calculator.compute(5) == 100

    # Each instance has its own cache
    assert first_calculator.calls == 1
    assert second_calculator.calls == 1

    assert first_calculator.compute(5) == 50
    assert second_calculator.compute(5) == 100

    assert first_calculator.calls == 1
    assert second_calculator.calls == 1


def test_weak_lru_reuses_cached_method() -> None:
    """Test that the weak_lru decorator reuses the cached method for the same instance."""
    calculator = ExpensiveCalculator(10)

    first_cached_method = calculator.compute
    second_cached_method = calculator.compute

    # Accessing the method again should not create a new cache
    assert first_cached_method is second_cached_method


def test_weak_lru_respects_maxsize() -> None:
    """Test that the weak_lru decorator respects the maxsize parameter."""

    class Calculator:
        def __init__(self) -> None:
            self.calls = 0

        @weak_lru(maxsize=1)
        def compute(self, value: int) -> int:
            self.calls += 1
            return value

    calculator = Calculator()

    assert calculator.compute(1) == 1
    assert calculator.compute(1) == 1
    assert calculator.calls == 1

    # This removes the result for argument 1 from the cache
    assert calculator.compute(2) == 2

    # Argument 1 has to be calculated again
    assert calculator.compute(1) == 1
    assert calculator.calls == 3

    assert calculator.compute.cache_info().maxsize == 1
    assert calculator.compute.cache_info().currsize == 1


def test_weak_lru_cache_clear_only_clears_one_instance() -> None:
    """Test that clearing the cache of one instance does not affect other instances."""
    first_calculator = ExpensiveCalculator(10)
    second_calculator = ExpensiveCalculator(20)

    assert first_calculator.compute(5) == 50
    assert second_calculator.compute(5) == 100

    first_calculator.compute.cache_clear()

    # The first instance has to calculate the value again
    assert first_calculator.compute(5) == 50
    assert first_calculator.calls == 2

    # The second instance still has its cached value
    assert second_calculator.compute(5) == 100
    assert second_calculator.calls == 1


def test_weak_lru_can_be_accessed_through_class() -> None:
    """Accessing the descriptor through the class should not require an instance"""
    assert ExpensiveCalculator.compute is ExpensiveCalculator.compute


def test_weak_lru_does_not_keep_instance_alive_through_cached_value() -> None:
    """The cache should not keep its instance alive through a cached value."""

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


def test_weak_lru_uses_assigned_method_name() -> None:
    """Test that the weak_lru decorator uses the assigned method name for caching,
    even if the original function has a different name."""

    def compute(self: Any, value: int) -> int:
        del self
        return value

    class Calculator:
        renamed_compute = weak_lru()(compute)

    calculator = Calculator()

    result = calculator.renamed_compute(5)

    # The cache works even when the class attribute has a different name
    assert result == 5
    assert calculator.renamed_compute(5) == 5
    assert calculator.renamed_compute.cache_info().hits == 1


def test_weak_lru_cache_does_not_retain_instance():
    """A weakly cached method should not keep its instance alive after use."""
    calculator = ExpensiveCalculator(10)
    calculator_ref = weakref.ref(calculator)

    assert calculator.compute(5) == 50

    del calculator
    gc.collect()

    assert calculator_ref() is None


def test_weak_lru_property():
    """Test that weak_lru_property returns the value and caches it per instance."""
    a = ExpensiveCalculator(10)
    assert a.prop == 20
    assert a.prop == 20
    assert a.calls == 1


def test_weak_lru_property_is_independent_per_instance() -> None:
    """Test that weak_lru_property caches the value independently for each instance."""
    first_calculator = ExpensiveCalculator(10)
    second_calculator = ExpensiveCalculator(20)

    assert first_calculator.prop == 20
    assert second_calculator.prop == 40

    assert first_calculator.prop == 20
    assert second_calculator.prop == 40

    assert first_calculator.calls == 1
    assert second_calculator.calls == 1


def test_weak_lru_property_accessed_through_class_returns_property() -> None:
    """Test that accessing weak_lru_property through the class returns the property object."""
    assert isinstance(ExpensiveCalculator.prop, property)


def test_weak_lru_property_rejects_assignment() -> None:
    """Test that assigning to a weak_lru_property raises AttributeError."""
    calculator = ExpensiveCalculator(10)

    with pytest.raises(AttributeError):
        calculator.prop = 5


def test_weak_lru_property_maxsize_zero_disables_caching() -> None:
    """Test that weak_lru_property with maxsize=0 recomputes the value on every access."""

    class Calculator:
        def __init__(self) -> None:
            self.calls = 0

        @weak_lru_property(maxsize=0)
        def value(self) -> int:
            self.calls += 1
            return self.calls

    calculator = Calculator()

    assert calculator.value == 1
    assert calculator.value == 2
    assert calculator.calls == 2


def test_weak_lru_property_does_not_cache_exceptions() -> None:
    """Test that an exception raised by weak_lru_property is not cached."""

    class Calculator:
        def __init__(self) -> None:
            self.calls = 0

        @weak_lru_property()
        def value(self) -> int:
            self.calls += 1
            if self.calls == 1:
                raise ValueError("first access fails")
            return 7

    calculator = Calculator()

    with pytest.raises(ValueError):
        _ = calculator.value

    assert calculator.value == 7
    assert calculator.calls == 2


def test_weak_lru_property_does_not_keep_instance_alive() -> None:
    """A weakly cached property should not keep its instance alive after use."""
    calculator = ExpensiveCalculator(10)
    calculator_ref = weakref.ref(calculator)

    assert calculator.prop == 20

    del calculator
    gc.collect()

    assert calculator_ref() is None


def test_exception_group_context_error():
    should_be_executed = "This should be executed"
    should_not_be_executed = "This should not be executed"

    executed_tokens = []
    with pytest.raises(IMErrorQueueNotExistsError) as exc_info:
        with IMErrorQueueNotExistsError.group("Message of the group") as eg:
            with eg.catch(KeyError, ValueError):
                raise ValueError("Test KeyError")

            with eg.catch(KeyError, ValueError):
                executed_tokens.append(should_be_executed)

            with eg.catch(KeyError):
                raise KeyError("This should be caught by the KeyError catch block")

        executed_tokens.append(should_not_be_executed)

    assert executed_tokens == [should_be_executed]  # Not executed tokens should not be executed
    assert isinstance(exc_info.value, IMErrorQueueNotExistsError)
    assert exc_info.value.args[0] == "Message of the group"

    assert len(exc_info.value.exceptions) == 2

    assert isinstance(exc_info.value.exceptions[0], ValueError)
    assert exc_info.value.exceptions[0].args[0] == "Test KeyError"

    assert isinstance(exc_info.value.exceptions[1], KeyError)
    assert (
        exc_info.value.exceptions[1].args[0] == "This should be caught by the KeyError catch block"
    )


def test_exception_group_lets_non_catched_through():
    """Test that exceptions that are not caught by the catch context manager are propagated."""
    with pytest.raises(NotImplementedError):  # ruff: ignore[multiple-with-statements]
        with IMErrorQueueNotExistsError.group("Message of the group") as eg:
            with eg.catch(KeyError, ValueError):
                raise NotImplementedError("Test KeyError")


class TestMapExceptions:
    """Tests for exception type mapping."""

    class NoArgumentError(Exception):
        def __init__(self) -> None:
            super().__init__()

    @pytest.mark.virtual
    def test_raises_the_mapped_exception(self):
        with (
            pytest.raises(IMStatusWordError) as error,
            map_exceptions({KeyError: IMStatusWordError}),
        ):
            raise KeyError("missing")

        assert isinstance(error.value.__cause__, KeyError)

    @pytest.mark.virtual
    def test_leaves_unmapped_exceptions(self):
        with pytest.raises(ValueError), map_exceptions({KeyError: IMStatusWordError}):
            raise ValueError("unmapped")

    @pytest.mark.virtual
    def test_supports_no_argument_exception_factories(self):
        """Mapped exceptions should not receive arguments from the original exception.

        Raises:
            KeyError: Raised inside the mapping context for the regression check.
        """
        with pytest.raises(self.NoArgumentError), map_exceptions({KeyError: self.NoArgumentError}):
            raise KeyError("missing")
