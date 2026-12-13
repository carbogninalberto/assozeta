"""Loopback Cloud API and SMTP doubles for the disposable browser installation."""
import argparse
import ipaddress
import json
import re
import socketserver
import threading
from collections import deque
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from uuid import uuid4

MAIL = deque(maxlen=50)
SENDS = deque(maxlen=50)
TRANSLATIONS = [
    ('promemoria', 'Ciao {{1}}, ti aspettiamo il {{2}} alle {{3}}.'),
    ('ricevuta', 'Ricevuta per {{1}}.'),
    ('conferma', 'Iscrizione confermata.'),
]


class Graph(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, body, status=200):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/fixture' and self.client_address[0] == '127.0.0.1':
            return self.reply({'mail': list(MAIL), 'sends': list(SENDS)})
        if self.headers.get('Authorization') != 'Bearer fixture-access':
            return self.reply({'error': {'code': 190}}, 401)
        if path.endswith('/12345'):
            return self.reply({'id': '12345'})
        if path.endswith('/67890/message_templates'):
            return self.reply({'data': [
                {'name': name, 'language': 'it', 'id': str(i), 'status': 'APPROVED',
                 'components': [{'type': 'BODY', 'text': body}]}
                for i, (name, body) in enumerate(TRANSLATIONS, 1)
            ]})
        return self.reply({}, 404)

    def do_POST(self):
        if self.headers.get('Authorization') != 'Bearer fixture-access':
            return self.reply({'error': {'code': 190}}, 401)
        body = json.loads(self.rfile.read(min(65536, int(self.headers['Content-Length']))))
        if self.path.endswith('/67890/message_templates'):
            return self.reply({'status': 'PENDING', 'id': '123'})
        if self.path.endswith('/12345/messages'):
            ref = 'wamid.' + str(uuid4())
            SENDS.append({'payload': body, 'id': ref})
            return self.reply({'messages': [{'id': ref}]})
        return self.reply({}, 404)


class SMTP(socketserver.StreamRequestHandler):
    """Plain SMTP relay for synthetic mail. Accept locally without forwarding."""

    def handle(self):
        self.connection.settimeout(10)
        self.wfile.write(b'220 localhost fixture\r\n')
        while line := self.rfile.readline(4096):
            if line.upper().startswith(b'EHLO'):
                self.wfile.write(b'250-localhost\r\n250 AUTH PLAIN\r\n')
                continue
            if line.upper().startswith(b'AUTH PLAIN'):
                self.wfile.write(b'235 OK\r\n')
                continue
            if line.upper().startswith(b'QUIT'):
                self.wfile.write(b'221 Bye\r\n')
                return
            if line.upper().startswith(b'DATA'):
                self.wfile.write(b'354 Send mail\r\n')
                data = bytearray()
                while chunk := self.rfile.readline(8192):
                    if chunk == b'.\r\n':
                        break
                    data.extend(chunk)
                    if len(data) > 1024 * 1024:
                        return
                message = BytesParser(policy=policy.default).parsebytes(data)
                address = str(message['To'])
                if address == 'giulia@example.org':
                    MAIL.append({'to': address, 'subject': str(message['Subject']),
                                 'text': message.get_body().get_content().replace('\r\n', '\n')})
                if address.endswith('.test') and message['Subject'] in (
                    'Conferma il nuovo indirizzo email', 'Indirizzo email modificato',
                ):
                    code = re.search(r'\b[0-9]{8}\b', message.get_body().get_content())
                    MAIL.append({'to': address, 'code': code.group() if code else None})
            self.wfile.write(b'250 localhost\r\n')


class MailCatcher(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--docker-bridge', type=ipaddress.IPv4Address,
                        help='Also accept fixture traffic on this private container bridge address')
    bridge = parser.parse_args().docker_bridge
    hosts = ['127.0.0.1']
    if bridge:
        if not bridge.is_private or bridge.is_unspecified:
            parser.error('Expected a private container bridge address')
        hosts.append(str(bridge))
    for host in hosts:
        for service in (ThreadingHTTPServer((host, 19810), Graph),
                        MailCatcher((host, 19811), SMTP)):
            threading.Thread(target=service.serve_forever, daemon=True).start()
    threading.Event().wait()
