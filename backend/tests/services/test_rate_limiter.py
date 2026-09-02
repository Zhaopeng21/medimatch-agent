from unittest.mock import Mock
import unittest

from redis.exceptions import ConnectionError

from medimatch.services.rate_limiter import (
    RateLimitExceededError,
    RateLimiterUnavailableError,
    RedisRateLimiter,
)


class RedisRateLimiterTests(unittest.TestCase):
    def test_limit_returns_retry_after_and_hashes_identifier(self):
        client = Mock()
        client.eval.side_effect = ([1, 60], [2, 59], [3, 58])
        limiter = RedisRateLimiter(client, key_prefix="test-medimatch")

        limiter.check(scope="chat", identifier="private-user-id", limit=2, window_seconds=60)
        limiter.check(scope="chat", identifier="private-user-id", limit=2, window_seconds=60)
        with self.assertRaises(RateLimitExceededError) as exceeded:
            limiter.check(scope="chat", identifier="private-user-id", limit=2, window_seconds=60)

        self.assertEqual(exceeded.exception.retry_after, 58)
        redis_key = client.eval.call_args.args[2]
        self.assertNotIn("private-user-id", redis_key)
        self.assertTrue(redis_key.startswith("test-medimatch:rate:chat:"))

    def test_redis_failure_is_explicit(self):
        client = Mock()
        client.eval.side_effect = ConnectionError("secret server details")
        limiter = RedisRateLimiter(client)

        with self.assertRaises(RateLimiterUnavailableError):
            limiter.check(scope="login", identifier="127.0.0.1", limit=10, window_seconds=60)


if __name__ == "__main__":
    unittest.main()
