from __future__ import annotations

import importlib
import inspect
import logging
from collections.abc import Iterable
from typing import Any

from agent_app.config.settings import Settings
from agent_app.middleware.base import AgentMiddleware
from agent_app.middleware.builtins import build_default_middlewares
from agent_app.middleware.manager import MiddlewareManager


MiddlewareFactoryResult = AgentMiddleware | MiddlewareManager | Iterable[AgentMiddleware]



def build_middleware_manager(settings: Settings, logger: logging.Logger | None = None) -> MiddlewareManager:
    manager = MiddlewareManager()

    if settings.enable_default_middlewares:
        manager.extend(build_default_middlewares(settings=settings, logger=logger))

    for factory_path in settings.middleware_factory_paths:
        manager.extend(load_middlewares_from_factory(factory_path, settings=settings, logger=logger))

    return manager



def load_middlewares_from_factory(
    factory_path: str,
    *,
    settings: Settings,
    logger: logging.Logger | None = None,
) -> list[AgentMiddleware]:
    factory = _load_factory(factory_path)
    created = _invoke_factory(factory, settings=settings, logger=logger)
    return _normalize_factory_output(factory_path, created)



def _load_factory(factory_path: str):
    module_name, attr_name = _split_factory_path(factory_path)
    module = importlib.import_module(module_name)
    factory = getattr(module, attr_name, None)
    if factory is None or not callable(factory):
        raise ValueError(f'Invalid middleware factory path: {factory_path}')
    return factory



def _split_factory_path(factory_path: str) -> tuple[str, str]:
    normalized = (factory_path or '').strip()
    if ':' in normalized:
        module_name, attr_name = normalized.split(':', 1)
    else:
        module_name, _, attr_name = normalized.rpartition('.')
    if not module_name or not attr_name:
        raise ValueError(
            'Middleware factory paths must look like "package.module:factory" or "package.module.factory".'
        )
    return module_name, attr_name



def _invoke_factory(factory, *, settings: Settings, logger: logging.Logger | None = None) -> MiddlewareFactoryResult:
    kwargs = {
        'settings': settings,
        'logger': logger,
    }

    try:
        signature = inspect.signature(factory)
    except (TypeError, ValueError):
        return factory()

    parameters = signature.parameters.values()
    accepts_var_kwargs = any(parameter.kind == inspect.Parameter.VAR_KEYWORD for parameter in parameters)
    accepted_kwargs = kwargs if accepts_var_kwargs else {
        key: value for key, value in kwargs.items() if key in signature.parameters
    }

    try:
        return factory(**accepted_kwargs)
    except TypeError as exc:
        raise ValueError(f'Failed to instantiate middleware factory {factory!r}: {exc}') from exc



def _normalize_factory_output(factory_path: str, created: MiddlewareFactoryResult) -> list[AgentMiddleware]:
    if isinstance(created, MiddlewareManager):
        return list(created.list_middlewares())
    if isinstance(created, AgentMiddleware):
        return [created]
    if isinstance(created, Iterable) and not isinstance(created, (str, bytes, bytearray)):
        middlewares = list(created)
        for middleware in middlewares:
            if not isinstance(middleware, AgentMiddleware):
                raise ValueError(
                    f'Middleware factory {factory_path} returned a non-middleware item: {middleware!r}'
                )
        return middlewares
    raise ValueError(
        f'Middleware factory {factory_path} must return AgentMiddleware, MiddlewareManager, or iterable of AgentMiddleware.'
    )
