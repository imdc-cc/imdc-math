import os
import unittest
from unittest.mock import Mock, patch
from urllib.request import Request

from mathesar.utils.imdc_endpoint import TailnetTLS, local_endpoint


HOST = 'imdcs-mac-studio.yak-spica.ts.net'
ORIGIN = f'https://{HOST}:10006'


def dns(*ips):
    return [(None, None, None, None, (ip, 10006)) for ip in ips]


class PrivateOperationsEndpointTest(unittest.TestCase):
    @patch.dict(os.environ, {'IMDC_OPERATIONS_URL': ORIGIN})
    @patch('socket.getaddrinfo')
    def test_only_all_tailnet_answers_are_accepted(self, lookup):
        lookup.return_value = dns('100.126.185.45', 'fd7a:115c:a1e0::a')
        self.assertEqual(local_endpoint(), ORIGIN + '/agent/mathesar')
        lookup.assert_called_once()
        for answers in ((), ('100.126.185.45', '203.0.113.1'), ('127.0.0.1',), ('fd00::1',), ('10.0.0.2',)):
            lookup.return_value = dns(*answers)
            with self.subTest(answers=answers), self.assertRaises(ValueError):
                local_endpoint()
        with patch.dict(os.environ, {'IMDC_OPERATIONS_URL': ORIGIN.replace('https:', 'http:')}):
            with self.assertRaises(ValueError):
                local_endpoint()

    @patch('socket.create_connection')
    @patch('socket.getaddrinfo')
    def test_dial_pins_ip_while_tls_retains_dns_name(self, lookup, dial):
        lookup.return_value = dns('100.126.185.45')
        handler = TailnetTLS()
        def transport(connection_factory, req, **kwargs):
            conn = connection_factory(req.host, **kwargs)
            self.assertEqual(conn.host, HOST)
            self.assertTrue(conn._context.check_hostname)
            with patch.object(conn._context, 'wrap_socket', return_value=Mock()) as tls:
                conn.connect()
            dial.assert_called_once_with(('100.126.185.45', 10006), conn.timeout, None)
            self.assertEqual(tls.call_args.kwargs['server_hostname'], HOST)
        with patch.object(handler, 'do_open', side_effect=transport):
            handler.https_open(Request(ORIGIN))
