import time
import unittest
from unittest.mock import patch

from dev.benchmarks.serving import clients
from dev.tests.tools.test_serving_benchmark import LoadScenarioTests

real = clients.load_roles


def delayed(*args, **kwargs):
    time.sleep(0.035)
    return real(*args, **kwargs)


with patch.object(clients, "load_roles", delayed):
    case = LoadScenarioTests(
        "test_the_clients_send_the_mix_spread_and_give_some_requests_up"
    )
    result = unittest.TextTestRunner(verbosity=2).run(case)
    raise SystemExit(not result.wasSuccessful())
