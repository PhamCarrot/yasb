import asyncio
import time
from collections.abc import Awaitable, Callable, Iterator

import pytest
from PyQt6.QtGui import QGuiApplication


@pytest.fixture
def run_loop(qapp: QGuiApplication) -> Iterator[Callable[[Awaitable[None]], None]]:
    def run(awaitable: Awaitable[None]) -> None:
        async def main() -> None:
            running = True

            async def pump() -> None:
                while running:
                    qapp.processEvents()
                    await asyncio.sleep(0.001)

            task = asyncio.ensure_future(pump())
            try:
                await awaitable
            finally:
                running = False
                await task

        asyncio.run(main())

    yield run


async def until(predicate: Callable[[], bool], timeout: float = 4) -> None:
    end = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < end, "Timed out waiting for media owner state"
        await asyncio.sleep(0.005)
