import asyncio
import logging
from a2a.server.tasks import DatabaseTaskStore
from a2a.types import Task


logger = logging.getLogger(__name__)

async def save(self, task: Task) -> None:
    """Saves or updates a task in the database."""
    await self._ensure_initialized()
    db_task = self._to_orm(task)
    try:
        async with self.async_session_maker.begin() as session:
            await session.merge(db_task)
            logger.debug(f'Task {task.id} saved/updated successfully.')
    except asyncio.CancelledError:
        logger.warning("Task save was cancelled")
    except Exception as e:
        logger.error(f"Failed to save task: {str(e)}")
        raise


DatabaseTaskStore.save = save


async def delete(self, task_id: str) -> None:
    """Deletes a task from the database by ID."""
    await self._ensure_initialized()
    try:
        async with self.async_session_maker.begin() as session:
            stmt = delete(self.task_model).where(self.task_model.id == task_id)
            result = await session.execute(stmt)
            # Commit is automatic when using session.begin()

            if result.rowcount > 0:
                logger.info(f'Task {task_id} deleted successfully.')
            else:
                logger.warning(
                    f'Attempted to delete nonexistent task with id: {task_id}'
                )
    except asyncio.CancelledError:
        logger.warning("Task delete was cancelled")
    except Exception as e:
        logger.error(f"Failed to save delete: {str(e)}")
        raise


DatabaseTaskStore.delete = delete
