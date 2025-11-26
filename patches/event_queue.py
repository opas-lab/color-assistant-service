import asyncio
import logging
import sys
from a2a.server.events import Event, EventQueue

logger = logging.getLogger(__name__)


async def enqueue_event(self, event: Event) -> None:
    """Enqueues an event to this queue and all its children.

    Args:
        event: The event object to enqueue.
    """
    async with self._lock:
        if self._is_closed:
            logger.warning("Queue is closed. Event will not be enqueued.")
            return

    logger.debug(f"Enqueuing event of type: {type(event)}")
    await self.queue.put(event)
    tasks = [asyncio.create_task(self.queue.join())]
    for child in self._children:
        await child.enqueue_event(event)
        tasks.append(asyncio.create_task(child.close()))
    await asyncio.wait(tasks, return_when=asyncio.ALL_COMPLETED)


# 替换原有的 enqueue_event
EventQueue.enqueue_event = enqueue_event


async def close(self) -> None:
    logger.debug("Closing EventQueue (patched).")
    async with self._lock:
        if self._is_closed:
            return
        self._is_closed = True
    tasks = []
    try:
        if sys.version_info >= (3, 13):
            self.queue.shutdown()
            for child in self._children:
                await child.close()
        else:
            tasks = [asyncio.create_task(self.queue.join())]
            for child in self._children:
                tasks.append(asyncio.create_task(child.close()))
            await asyncio.wait(tasks, return_when=asyncio.ALL_COMPLETED)
    except asyncio.CancelledError:
        logger.info("EventQueue close tasks were cancelled during shutdown (handled)")
    except Exception as e:
        logger.error(f"Error closing EventQueue (patched): {str(e)}", exc_info=True)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        for child in self._children:
            if not (hasattr(child, "_is_closed") and child._is_closed):
                try:
                    await child.close()
                except Exception as e:
                    logger.warning(f"Failed to force close child: {str(e)}")


EventQueue.close = close
