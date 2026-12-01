import contextlib
import functools
from collections.abc import Callable, Generator, Mapping, Sequence
from typing import Any, Generic, Optional, TypeVar, cast


class _ExceptionGroupWrapper:
    """Wrapper for grouping exceptions in an exception group context manager."""

    def __init__(self) -> None:
        self.exceptions: list[BaseException] = []

    @contextlib.contextmanager
    def catch(
        self,
        *exception_types: type[BaseException],
    ) -> Generator[None, None, None]:
        """Context manager that catches exceptions of the given types.

        It saves the caught exceptions in the `exceptions` attribute of the wrapper,
        which can be used to raise an exception group after the context manager exits.
        """
        try:
            yield
        except exception_types as e:
            self.exceptions.append(e)


class ExceptionGroupContextError(ExceptionGroup[Exception]):
    """Base class for exceptions that can be used as context for grouping exceptions."""

    @classmethod
    @contextlib.contextmanager
    def group(cls, message: str = "") -> Generator["_ExceptionGroupWrapper", None, None]:
        """Context manager that allows grouping exceptions into an exception group.

        Yields:
            _ExceptionGroupWrapper: A wrapper that can be used to catch exceptions and group them.

        Example:
            with ExceptionGroupContextError.group("Multiple errors occurred") as grp:
                with grp.catch(ValueError):
                    raise ValueError("Invalid value")
                with grp.catch(TypeError):
                    raise TypeError("Invalid type")
        """
        grp = _ExceptionGroupWrapper()

        try:
            yield grp
        finally:
            if grp.exceptions:
                raise cls(message, cast("Sequence[Exception]", grp.exceptions))


_T = TypeVar("_T")


class _WeakLRUDescriptor(Generic[_T]):
    """Descriptor that creates an independent LRU cache per instance."""

    def __init__(
        self,
        func: Callable[..., _T],
        # *,
        maxsize: Optional[int],
        typed: bool,
    ) -> None:
        # Original undecorated method
        self._func = func

        # Configuration passed directly to functools.lru_cache
        self._maxsize = maxsize
        self._typed = typed

        # Name used to store the cached method in the instance
        # Set later by __set_name__
        self._cache_attribute: Optional[str] = None

        # Preserve the original method's name, documentation, and other metadata
        functools.update_wrapper(self, func)  # type: ignore[arg-type]

    def __set_name__(self, owner: type[Any], name: str) -> None:
        """Receive the attribute name when the owner class is created.

        For example:

            class Owner:
                @weak_lru()
                def cached_value(self): ...

        Python calls:

            descriptor.__set_name__(Owner, "cached_value")
        """
        # Use a separate instance attribute for each decorated method
        self._cache_attribute = f"__weak_lru_cache_{name}"

    def __get__(
        self,
        instance: Any,
        owner: Optional[type[Any]] = None,
    ) -> Any:
        """Return the cached method associated with an instance.

        Raises:
            RuntimeError: if the descriptor was not initialized
        """
        if instance is None:
            # Plain function keeps the original signature introspectable.
            return self._func

        if self._cache_attribute is None:
            # Should not happen during normal use because Python calls
            # __set_name__ when the class is created
            raise RuntimeError("weak_lru descriptor has not been initialized")

        try:
            # Reuse the cache already created for this instance
            return instance.__dict__[self._cache_attribute]
        except KeyError:
            # No cache exists for this instance yet
            pass

        # Bind the original method to this instance
        bound_method = self._func.__get__(instance, owner)

        # Create an independent LRU cache for this instance
        cached_method = functools.lru_cache(
            maxsize=self._maxsize,
            typed=self._typed,
        )(bound_method)

        # Keep the cached method on the instance instead of the class
        instance.__dict__[self._cache_attribute] = cached_method

        return cached_method


def weak_lru(
    maxsize: Optional[int] = 128,
    typed: bool = False,
) -> Callable[[Callable[..., _T]], Callable[..., _T]]:
    """Cache method results using an independent LRU cache per instance.

    The cache is owned by the instance rather than by the decorated class.
    Consequently, cached values that reference the instance do not keep it
    reachable through a class-level cache.

    Args:
        maxsize: Maximum number of entries retained by each instance.
            If None, the cache can grow without bound.
        typed: If True, arguments of different types are cached separately.

    Returns:
        A decorated method with a per-instance LRU cache.
    """

    def decorator(func: Callable[..., _T]) -> Callable[..., _T]:
        descriptor = _WeakLRUDescriptor(func, maxsize, typed)
        return cast("Callable[..., _T]", descriptor)

    return decorator


class _WeakLRUProperty(property):
    def __init__(
        self,
        func: Callable[..., _T],
        *,
        maxsize: Optional[int],
        typed: bool,
    ) -> None:
        # Original undecorated method
        self._func = func
        self._descriptor = _WeakLRUDescriptor(func, maxsize=maxsize, typed=typed)

    def __set_name__(self, owner: type[Any], name: str) -> None:
        super().__set_name__(owner, name)  # type: ignore[misc]
        self._descriptor.__set_name__(owner, name)

    def __get__(self, instance: Any, owner: Optional[type[Any]] = None) -> Any:
        if instance is None:
            return self
        return self._descriptor.__get__(instance, owner)()


def weak_lru_property(
    *,
    maxsize: Optional[int] = 128,
    typed: bool = False,
) -> Callable[[Callable[..., _T]], _WeakLRUProperty]:
    def decorator(func: Callable[..., _T]) -> _WeakLRUProperty:
        return _WeakLRUProperty(func, maxsize=maxsize, typed=typed)

    return decorator


@contextlib.contextmanager
def map_exceptions(
    mapping: Mapping[type[Exception], Callable[[], Exception]],
) -> Generator[None, None, None]:
    """Context manager that raises a mapped exception instead of the caught one.

    Args:
        mapping: exception type to a zero-argument exception factory.

    Yields:
        None, while the wrapped code runs.

    Raises:
        Exception: the mapped exception, when a mapped exception type is raised.

    Example:
        with map_exceptions({ILRegisterNotFoundError: IMRegisterNotExistError}):
            servo.read("MON_DIST_STATUS", subnode=0)
    """
    try:
        yield
    except tuple(mapping) as exc:
        exception_factory = next(
            mapped for caught, mapped in mapping.items() if isinstance(exc, caught)
        )
        raise exception_factory() from exc
