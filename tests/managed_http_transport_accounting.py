"""Verify which benchmark HTTP outcomes can count, without making network requests."""
from http.client import RemoteDisconnected
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

from benchmark_managed_http_mix import Busy, ReadTransportLoss, compare_fixed, http, phase


class TransportAccounting(TestCase):
    def test_query_without_response_is_not_a_success_or_a_busy_rejection(self):
        for error in (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, RemoteDisconnected):
            with self.subTest(error=error):
                fixture = Mock()
                fixture.request.side_effect = error()
                with patch("benchmark_managed_http_mix.HTTPConnection", return_value=fixture):
                    with self.assertRaises(ReadTransportLoss) as caught:
                        http(0, "query", "ASK {}")
                    self.assertIsInstance(caught.exception.__cause__, error)
                fixture.request.assert_called_once()
                fixture.getresponse.assert_not_called()
                fixture.close.assert_called_once()

    def test_fixed_schedule_accounts_for_a_lost_read_without_a_latency_sample(self):
        options = SimpleNamespace(reads_per_client_second=3, writes_per_second=3, seconds=1,
                                  readers=1, items=32, batch=4)
        clock = [0, 0, 0, 333_333_333, 333_333_333, 666_666_666, 666_666_666,
                 666_666_667, 1_000_000_000, 1_000_000_000]
        with (patch("benchmark_managed_http_mix.perf_counter_ns", side_effect=clock),
              patch("benchmark_managed_http_mix.read", side_effect=[ReadTransportLoss(), Busy(), 0]) as read):
            report = phase(0, options, writable=False)
        self.assertEqual(read.call_count, 3)
        self.assertEqual({k: report["read"][k] for k in (
            "offered", "attempts", "completed", "busy", "transport_loss", "missed_before_dispatch")},
            {"offered": 3, "attempts": 3, "completed": 1, "busy": 1, "transport_loss": 1,
             "missed_before_dispatch": 0})
        self.assertTrue(all(value is None for value in report["read"]["latency"].values()))
        profile = {"idle": report, "mixed": report, "verified": {
            "starting_rdf_sha256": "same", "starting_wal_segments": 0,
            "sorted_rdf_sha256": "same", "reopened_wal_segments": 0}}
        comparison = compare_fixed({"standard": profile, "bounded": profile})
        self.assertFalse(comparison["matched_load"])
        self.assertFalse(comparison["all_offered_completed"])

    def test_closed_loop_smoke_bounds_work_without_hiding_unknown_writes(self):
        options = SimpleNamespace(reads_per_client_second=None, writes_per_second=None, seconds=60,
                                  readers=2, items=32, batch=4, smoke=True)
        with (patch("benchmark_managed_http_mix.read", return_value=0) as read,
              patch("benchmark_managed_http_mix.http", return_value=None) as write):
            report = phase(0, options, writable=True)
        self.assertEqual(read.call_count, 4)
        self.assertEqual(write.call_count, 2)
        self.assertEqual(report["read"]["completed"], 4)
        self.assertEqual(report["write"]["commits"], 2)
        with (patch("benchmark_managed_http_mix.read", return_value=0),
              patch("benchmark_managed_http_mix.http", side_effect=BrokenPipeError()) as write):
            with self.assertRaises(BrokenPipeError):
                phase(0, options, writable=True)
        write.assert_called_once()

    def test_unknown_write_fails_without_resending(self):
        for step in ("request", "getresponse"):
            with self.subTest(step=step):
                fixture = Mock()
                getattr(fixture, step).side_effect = BrokenPipeError()
                with patch("benchmark_managed_http_mix.HTTPConnection", return_value=fixture):
                    with self.assertRaises(BrokenPipeError):
                        http(0, "update", "INSERT DATA {}")
                fixture.request.assert_called_once()
                fixture.close.assert_called_once()

    def test_conclusive_busy_and_malformed_response_remain_distinct(self):
        for code, expected in (("busy", Busy), ("unrelated", RuntimeError)):
            with self.subTest(code=code):
                fixture = Mock()
                reply = fixture.getresponse.return_value
                reply.status = 503
                reply.getheader.side_effect = lambda name, default=None: (
                    "1" if name == "X-TripleBit-API-Version" else default)
                reply.read.return_value = ('{"code":"' + code + '"}').encode("ascii")
                with patch("benchmark_managed_http_mix.HTTPConnection", return_value=fixture):
                    with self.assertRaises(expected):
                        http(0, "query", "ASK {}")
                fixture.request.assert_called_once()
                fixture.close.assert_called_once()


if __name__ == "__main__":
    main(verbosity=2)
