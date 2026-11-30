"""Private HTTP transport for the Mathesar-to-Operations calculation bridge."""
import http.client
import ipaddress
import os
import socket
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError('Operations redirected the request.')


TAILNET_RANGES = (ipaddress.ip_network('100.64.0.0/10'), ipaddress.ip_network('fd7a:115c:a1e0::/48'))


def tailnet_addresses(host, port):
    addresses = tuple(dict.fromkeys(
        addr[0] for _, _, _, _, addr in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ))
    if not addresses or any(not any(ipaddress.ip_address(ip) in net for net in TAILNET_RANGES) for ip in addresses):
        raise ValueError('The private TLS hostname must resolve exclusively to Tailscale addresses.')
    return addresses


class TailnetTLS(HTTPSHandler):
    """Dial an approved IP, retaining the configured DNS name for TLS/SNI."""
    def https_open(self, req):
        host = urlsplit(req.full_url).hostname
        if not host or not host.endswith('.ts.net'):
            return super().https_open(req)

        def connection(hostport, **kwargs):
            conn = http.client.HTTPSConnection(hostport, **kwargs)
            addresses = tailnet_addresses(conn.host, conn.port)

            def dial(_address, timeout, source_address):
                for ip in addresses:
                    try:
                        return socket.create_connection((ip, conn.port), timeout, source_address)
                    except OSError:
                        if ip == addresses[-1]:
                            raise
            conn._create_connection = dial
            return conn

        return self.do_open(connection, req, context=self._context)


def local_endpoint():
    url = urlsplit(os.environ.get('IMDC_OPERATIONS_URL', ''))
    host = url.hostname
    if host and host.endswith('.ts.net'):
        if url.scheme != 'https':
            raise ValueError('Use HTTPS for the private Tailscale hostname.')
        tailnet_addresses(host, url.port or 443)
    elif host not in {'localhost', 'host.docker.internal', 'host.containers.internal', 'operations'}:
        try:
            ip = ipaddress.ip_address(host or '')
        except ValueError:
            raise ValueError('Configure a private Operations address.') from None
        if not (ip.is_loopback or any(ip in net for net in (
                ipaddress.ip_network('10.0.0.0/8'), ipaddress.ip_network('172.16.0.0/12'),
                ipaddress.ip_network('192.168.0.0/16'), ipaddress.ip_network('100.64.0.0/10'),
                ipaddress.ip_network('fc00::/7')))):
            raise ValueError('Configure a private Operations address.')
    if (url.scheme not in {'http', 'https'} or url.username or url.password or url.path not in ('', '/')
            or url.query or url.fragment):
        raise ValueError('Configure the private Operations origin.')
    return f'{url.scheme}://{url.netloc}/agent/mathesar'
