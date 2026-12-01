"""Queue policy checks without depending on a particular traffic trace."""
import unittest

from lab.s2.policy import MAX_WORKERS, Obs, policy_cpu, policy_queue
from lab.s2.sim import replay


def observation(**changes):
    return Obs(**(dict(t=0, waiting=0, running=0, ready=1, starting=0,
                      cpu=0.15, cold_s=10, capacity=8) | changes))


class QueuePolicyTests(unittest.TestCase):
    def test_queue_scales_up_despite_low_cpu_and_caps_at_maximum(self):
        self.assertGreater(policy_queue(observation(waiting=80), {}), 1)
        self.assertEqual(policy_queue(observation(waiting=100000), {}), MAX_WORKERS)

    def test_starting_workers_are_counted_without_cancelling_or_duplicating_them(self):
        self.assertEqual(policy_queue(observation(waiting=80, starting=2), {}), 3)
        self.assertEqual(policy_queue(observation(starting=2), {}), 3)

    def test_scale_down_waits_for_cold_start_and_quiet_period(self):
        mem = {}
        policy_queue(observation(waiting=80, cold_s=40), mem)
        self.assertEqual(policy_queue(observation(t=30, ready=6, cold_s=40), mem), 6)
        self.assertEqual(policy_queue(observation(t=45, ready=6, cold_s=40), mem), 1)

    def test_running_work_keeps_enough_capacity(self):
        mem = {}
        policy_queue(observation(ready=6), mem)
        self.assertEqual(policy_queue(observation(t=45, ready=6, running=40), mem), 5)

    def test_replay_handles_different_seeds_and_cold_starts(self):
        for seed in (23, 73, 1341):
            for cold in (0.3, 10, 40):
                with self.subTest(seed=seed, cold=cold):
                    cpu = replay(policy_cpu, seed, cold)
                    queue = replay(policy_queue, seed, cold)
                    self.assertEqual(queue['served'], cpu['served'])
                    self.assertLess(queue['cost'], cpu['cost'])
                    self.assertLess(queue['p95_wait_s'], cpu['p95_wait_s'])


if __name__ == '__main__':
    unittest.main()
