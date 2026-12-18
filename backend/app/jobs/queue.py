from typing import Any, Protocol

from arq.connections import ArqRedis


class JobQueue(Protocol):
    """Somewhere to put jobs for the worker.

    Locally the queue is in Redis (ArqJobQueue). In production it can be another
    service (Google Cloud Tasks, Phase 4) by adding a class with the same method.
    """

    async def enqueue(self, function: str, **arguments: Any) -> None:
        """Ask the worker to run `function` with these arguments, soon."""
        ...


class ArqJobQueue:
    """Jobs kept in Redis, run by an arq worker (`make worker`)."""

    def __init__(self, redis: ArqRedis) -> None:
        self.redis = redis

    async def enqueue(self, function: str, **arguments: Any) -> None:
        await self.redis.enqueue_job(function, **arguments)
