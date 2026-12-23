"""
MicroPython Gmail SMTP Email Sender for ESP32
Uses Gmail's SMTP server with App Password authentication
"""

import binascii
import gc
import socket
import ssl


class GmailSender:
    def __init__(self, gmail_user, app_password):
        """Initialize with Gmail username and App Password"""
        self.gmail_user = gmail_user
        self.app_password = app_password.replace(" ", "").replace("-", "")
        self.smtp_server = "smtp.gmail.com"
        self.smtp_port = 465  # SSL port

    def _encode_base64(self, message):
        """Encode a string to base64 using built-in binascii"""
        if isinstance(message, str):
            message = message.encode("utf-8")
        return binascii.b2a_base64(message).strip().decode("ascii")

    def _read_response(self, server):
        """Read a complete single- or multi-line SMTP response"""
        lines = []
        while True:
            raw = server.readline()
            if not raw:
                break
            line = raw.decode()
            lines.append(line)
            # Final SMTP response line has a space at index 3 (e.g. "250 OK")
            if len(line) >= 4 and line[3] == " ":
                break
        return "".join(lines)

    def _wrap_ssl(self, sock):
        """Wrap a connected TCP socket with TLS"""
        if hasattr(ssl, "SSLContext"):
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.verify_mode = ssl.CERT_NONE
            return ctx.wrap_socket(sock, server_hostname=self.smtp_server)
        return ssl.wrap_socket(sock, server_hostname=self.smtp_server)

    def send_email(self, to_emails, subject, message):
        """Send email through Gmail SMTP"""
        if isinstance(to_emails, str):
            to_emails = [to_emails]

        recipients_str = ", ".join(to_emails)

        print("Creating socket connection to Gmail...")
        sock = None
        server = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(15)

            print(f"Resolving {self.smtp_server}...")
            addr = socket.getaddrinfo(self.smtp_server, self.smtp_port)[0][-1]
            print(f"Resolved to {addr}")

            print(f"Connecting to {self.smtp_server}:{self.smtp_port}...")
            sock.connect(addr)

            print("Wrapping with SSL...")
            server = self._wrap_ssl(sock)

            response = self._read_response(server)
            print("Server response:", response)
            if not response.startswith("220"):
                raise Exception("SMTP Server not ready")

            print("Sending EHLO...")
            server.send(b"EHLO ESP32-C3-Sump-Alarm\r\n")
            response = self._read_response(server)
            print("Server response:", response)

            print("Authenticating...")
            server.send(b"AUTH LOGIN\r\n")
            response = self._read_response(server)
            print("Server response:", response)

            gc.collect()
            server.send((self._encode_base64(self.gmail_user) + "\r\n").encode())
            response = self._read_response(server)
            print("Server response:", response)

            gc.collect()
            server.send((self._encode_base64(self.app_password) + "\r\n").encode())
            response = self._read_response(server)
            print("Server response:", response)
            if not response.startswith("235"):
                raise Exception("Authentication failed")

            print("Setting sender...")
            server.send(f"MAIL FROM: <{self.gmail_user}>\r\n".encode())
            response = self._read_response(server)
            print("Server response:", response)

            print("Setting recipients...")
            for email in to_emails:
                server.send(f"RCPT TO: <{email}>\r\n".encode())
                response = self._read_response(server)
                print(f"Server response for {email}:", response)
                if not response.startswith("250"):
                    print(f"Warning: Recipient {email} not accepted")

            print("Starting data transmission...")
            server.send(b"DATA\r\n")
            response = self._read_response(server)
            print("Server response:", response)

            email_message = (
                f"From: Sump Alarm <{self.gmail_user}>\r\n"
                f"To: {recipients_str}\r\n"
                f"Subject: {subject}\r\n"
                f"Content-Type: text/plain; charset=utf-8\r\n"
                f"\r\n"
                f"{message}\r\n"
                f".\r\n"
            )

            server.send(email_message.encode("utf-8"))
            response = self._read_response(server)
            print("Server response:", response)
            if not response.startswith("250"):
                raise Exception("Email not accepted by server")

            print("Closing connection...")
            server.send(b"QUIT\r\n")
            response = self._read_response(server)
            print("Server response:", response)

            print("Email sent successfully!")
            return True

        except Exception as e:
            print(f"Failed to send email: {e}")
            return False
        finally:
            if server:
                try:
                    server.close()
                except Exception:
                    pass
            elif sock:
                try:
                    sock.close()
                except Exception:
                    pass
