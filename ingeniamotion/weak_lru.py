"""Per-instance LRU cache decorators. Shared copy: edit here and run sync_weak_lru.ps1."""

import functools
from collections.abc import Callable
from types import MethodType
from typing import Any, Optional, Protocol, TypeVar, cast

_T = TypeVar("_T")
_ResultT_co = TypeVar("_ResultT_co", covariant=True)


class _WeakLRUMethod(Protocol[_ResultT_co]):
    """Typed view of a method wrapped by `weak_lru`."""

    def __call__(self, *args: Any, **kwargs: Any) -> _ResultT_co: ...

    def cache_clear(self) -> None: ...

    def cache_info(self) -> Any: ...


def _cache_attribute_name(owner: type, name: str) -> str:
    # Owner-qualified so a subclass override does not share the parent's cache slot.
    return f"__weak_lru_cache_{owner.__qualname__}_{name}"


class _WeakLRUDescriptor(staticmethod):  # type: ignore[type-arg]
    """Gives each instance its own LRU cache for the decorated method.

    Subclasses `staticmethod` because pydantic ignores staticmethod objects in model
    namespaces, but rejects arbitrary descriptor objects.
    """

    def __init__(self, func: Callable[..., Any], maxsize: Optional[int], typed: bool) -> None:
        super().__init__(func)
        self._func = func
        self._maxsize = maxsize
        self._typed = typed
        self._cache_attribute = ""

    def __set_name__(self, owner: type, name: str) -> None:
        self._cache_attribute = _cache_attribute_name(owner, name)

    def __get__(self, instance: Any, _owner: Optional[type] = None) -> Any:
        # Plain function on class access keeps the original signature introspectable.
        if instance is None:
            return self._func
        # Python calls __set_name__ at class creation, so this only fails on manual use.
        if not self._cache_attribute:
            raise RuntimeError("weak_lru descriptor has not been initialized")
        cached_method = instance.__dict__.get(self._cache_attribute)
        if cached_method is None:
            # Create an independent LRU cache for this instance.
            cached_method = functools.lru_cache(maxsize=self._maxsize, typed=self._typed)(
                MethodType(self._func, instance)
            )
            # Stored on the instance, not the class, so the cache is freed with the instance.
            instance.__dict__[self._cache_attribute] = cached_method
        return cached_method


class _WeakLRUProperty(property):
    """Property whose value is cached per instance."""

    def __init__(self, func: Callable[..., Any], maxsize: Optional[int], typed: bool) -> None:
        self._method = _WeakLRUDescriptor(func, maxsize, typed)
        super().__init__(self._read)

    def __set_name__(self, owner: type, name: str) -> None:
        self._method.__set_name__(owner, name)

    def _read(self, instance: Any) -> Any:
        return self._method.__get__(instance)()


def weak_lru(
    maxsize: Optional[int] = 128, typed: bool = False
) -> Callable[[Callable[..., _ResultT_co]], _WeakLRUMethod[_ResultT_co]]:
    """Cache method results in an LRU cache kept per instance.

    Use on instance methods instead of `functools.lru_cache`, which keeps every instance alive.

    Args:
        maxsize: maximum number of results kept per instance. None means unbounded.
        typed: if True, arguments of different types are cached separately.

    Returns:
        decorator that wraps the method with a per-instance cache.
    """

    def decorator(func: Callable[..., _ResultT_co]) -> _WeakLRUMethod[_ResultT_co]:
        return cast(
            "_WeakLRUMethod[_ResultT_co]", _WeakLRUDescriptor(func, maxsize=maxsize, typed=typed)
        )

    return decorator


def weak_lru_property(
    *, maxsize: Optional[int] = 128, typed: bool = False
) -> Callable[[Callable[[Any], _T]], property]:
    """Cache a property value in an LRU cache kept per instance.

    Args:
        maxsize: maximum number of values kept per instance. None means unbounded.
        typed: if True, arguments of different types are cached separately.

    Returns:
        decorator that wraps the property getter with a per-instance cache.
    """

    def decorator(func: Callable[[Any], _T]) -> property:
        return _WeakLRUProperty(func, maxsize, typed)

    return decorator
