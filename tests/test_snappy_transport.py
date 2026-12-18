"""不联网、不读取设备身份：检查 Snappy 库查找与压缩响应。"""
import os
import http.client
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'cloud'))
import 官方同步探针 as p


class Response:
    def __init__(self, data, compression='2'):
        self.data = data
        self.headers = {'Kb-CompressionType': compression}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def read(self, limit):
        return self.data[:limit]


class Transport:
    def __init__(self, response):
        self.response = response

    def open(self, *_args, **_kwargs):
        return self.response


class SnappyTransportTest(unittest.TestCase):
    def request(self, data, encrypted=False, compression='2'):
        # 使用合成密钥，跳过会读取设备身份的构造器。
        probe = p.Probe.__new__(p.Probe)
        probe.key = b'0123456789ABCDEF0123456789ABCDEF'
        probe.offset = 0
        probe.task = 1
        payload = p.aes(data, probe.key, True) if encrypted else data
        probe.http = Transport(Response(payload, compression))
        return probe.request('/api_v2' if encrypted else '/timestamp', b'')

    def test_literal_compressed_response(self):
        # Snappy 原始块：长度为 5，literal 长度标签为 0x10。
        for encrypted in [False, True]:
            with self.subTest(encrypted=encrypted):
                self.assertEqual(self.request(b'\x05\x10hello', encrypted), b'hello')
                self.assertEqual(self.request(b'\x00', encrypted), b'')

    def test_missing_library_is_clear_error(self):
        with patch.dict(os.environ, {'WETYPE_SNAPPY_LIBRARY': ''}):
            with patch.object(p.ctypes.util, 'find_library', return_value=None):
                with patch.object(p.ctypes, 'CDLL') as load:
                    with self.assertRaisesRegex(RuntimeError, 'Snappy'):
                        p.snappy_decompress(b'\x00')
                    load.assert_not_called()

    def test_explicit_library_skips_lookup(self):
        actual = os.environ.get('WETYPE_SNAPPY_LIBRARY') or p.ctypes.util.find_library('snappy')
        self.assertIsNotNone(actual, '测试需要 libsnappy')
        with patch.dict(os.environ, {'WETYPE_SNAPPY_LIBRARY': actual}):
            with patch.object(p.ctypes.util, 'find_library', side_effect=AssertionError('不应查找系统库')):
                self.assertEqual(p.snappy_decompress(b'\x05\x10hello'), b'hello')

    def test_invalid_and_oversized_response(self):
        for data in [b'invalid snappy', b'\x81\x80\x80\x01']:
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    self.request(data)

    def test_plain_and_unknown_compression(self):
        self.assertEqual(self.request(b'test', compression='1'), b'test')
        with self.assertRaises(ValueError):
            self.request(b'test', compression='3')


class CloudTransportTest(unittest.TestCase):
    def setUp(self):
        with patch.object(p, 'shared_key', return_value=b'0123456789ABCDEF0123456789ABCDEF'):
            self.probe = p.Probe({'uin': 1})
        self.probe.timeout = 1.2
        self.connection = MagicMock()
        self.response = self.connection.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.response.headers = {'Kb-CompressionType': '1'}
        self.response.read.return_value = p.aes(b'hello', self.probe.key, True)
        factory = patch.object(p.http.client, 'HTTPSConnection', return_value=self.connection)
        self.factory = factory.start()
        self.addCleanup(factory.stop)
        self.addCleanup(self.probe.close)

    def query(self):
        return self.probe.request('/api_v2', b'query', 2, service_command=4329)

    def test_reuse(self):
        self.assertEqual(self.query(), b'hello')
        self.assertEqual(self.query(), b'hello')
        self.factory.assert_called_once_with('wetype.weixin.qq.com', timeout=1.2)
        self.assertEqual(self.connection.request.call_count, 2)
        self.assertEqual(self.probe.task, 3)

    def test_disconnected_reused_connection_retries_once(self):
        self.query()
        self.connection.request.side_effect = [BrokenPipeError(), None]
        self.assertEqual(self.query(), b'hello')
        self.connection.close.assert_called_once()
        self.assertEqual(self.factory.call_count, 2)
        self.assertEqual(self.connection.request.call_count, 3)

    def test_fresh_connection_failure_does_not_retry(self):
        self.connection.getresponse.side_effect = http.client.RemoteDisconnected()
        with self.assertRaises(http.client.RemoteDisconnected):
            self.query()
        self.factory.assert_called_once()
        self.assertIsNone(self.probe.conn)

    def test_timeout_does_not_retry(self):
        self.query()
        self.connection.getresponse.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.query()
        self.factory.assert_called_once()
        self.assertIsNone(self.probe.conn)

    def test_http_error_does_not_retry_or_decode(self):
        self.query()
        self.response.status = 503
        with self.assertRaises(p.urllib.error.HTTPError) as error:
            self.query()
        self.assertEqual(error.exception.code, 503)
        self.response.read.assert_called_once()
        self.factory.assert_called_once()
        self.assertIsNone(self.probe.conn)

    def test_oversized_response_closes_connection(self):
        self.response.read.return_value = b'x' * (2*1024*1024+1)
        with self.assertRaisesRegex(ValueError, 'response too large'):
            self.query()
        self.assertIsNone(self.probe.conn)

    def test_sync_request_uses_original_transport(self):
        self.probe.http = MagicMock()
        self.probe.http.open.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.probe.request('/api_v2', b'write', 41)
        self.probe.http.open.assert_called_once()
        self.factory.assert_not_called()


if __name__ == '__main__':
    unittest.main()
