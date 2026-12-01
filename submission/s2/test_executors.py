"""Small regression checks for the student process and async runners."""
import asyncio
import importlib
import unittest
from unittest.mock import patch

from lab.s2.executors import run_async, run_processes


class ProcessTests(unittest.TestCase):
    def test_multiple_arguments_and_result_order(self):
        self.assertEqual(run_processes(pow, [(2, 5), (7, 2, 5), (3, 3)], 2), [32, 4, 27])

    def test_worker_exception_reaches_caller(self):
        with self.assertRaises(ZeroDivisionError):
            run_processes(divmod, [(1, 0)], 1)

    def test_importing_demo_does_not_start_pool(self):
        with patch("concurrent.futures.ProcessPoolExecutor") as pool:
            importlib.import_module("lab.s2.demo_spawn")
            pool.assert_not_called()


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_concurrency_limit_and_result_order(self):
        active = peak = 0

        async def job(i, offset):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep((6 - i) * 0.005)
                return i + offset
            finally:
                active -= 1

        result = await run_async(job, [(i, 10) for i in range(6)], 2)
        self.assertEqual(result, list(range(10, 16)))
        self.assertEqual(peak, 2)

    async def test_empty_tasks_and_invalid_worker_count(self):
        self.assertEqual(await run_async(asyncio.sleep, [], 2), [])
        with self.assertRaises(ValueError):
            await run_async(asyncio.sleep, [], 0)

    async def test_task_exception_reaches_caller(self):
        async def fail():
            raise ValueError("task failed")

        with self.assertRaisesRegex(ValueError, "task failed"):
            await run_async(fail, [()], 1)


if __name__ == "__main__":
    unittest.main()
