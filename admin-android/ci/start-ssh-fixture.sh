#!/usr/bin/env bash
# CI runner only. Never run this fixture on the production VDS.
set -euo pipefail
umask 077
dir="$RUNNER_TEMP/admin-ssh"
mkdir -m 700 "$dir"
ssh-keygen -q -t rsa -b 3072 -m PEM -N '' -f "$dir/client"
ssh-keygen -q -t ecdsa -b 256 -N '' -f "$dir/host"
ssh-keygen -q -t ecdsa -b 256 -N '' -f "$dir/wrong-host"
sudo useradd --create-home --shell /usr/sbin/nologin ventry-tunnel
# Unlock the synthetic account without enabling any password auth.
sudo usermod -p "$(openssl passwd -6 "$(openssl rand -hex 32)")" ventry-tunnel
sudo mkdir -p /run/sshd
sudo install -m 0644 "$dir/client.pub" /etc/ssh/ventry-admin-ci.authorized_keys
cat > "$dir/sshd.conf" <<CONF
Port 2222
ListenAddress 127.0.0.1
HostKey $dir/host
PidFile $dir/sshd.pid
AuthorizedKeysFile /etc/ssh/ventry-admin-ci.authorized_keys
AllowUsers ventry-tunnel
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey
UsePAM no
AllowTcpForwarding local
PermitOpen 127.0.0.1:18443 127.0.0.1:18444
AllowStreamLocalForwarding no
AllowAgentForwarding no
X11Forwarding no
PermitTTY no
MaxSessions 0
CONF
sudo /usr/sbin/sshd -t -f "$dir/sshd.conf"
sudo /usr/sbin/sshd -f "$dir/sshd.conf" -E "$dir/sshd.log"
python3 -u - <<'PY' > "$dir/echo.log" 2>&1 &
import socketserver, threading
class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.sendall(str(self.server.server_address[1]).encode()+b'\n')
servers=[socketserver.TCPServer(('127.0.0.1',p),Handler) for p in (18443,18444)]
for s in servers: threading.Thread(target=s.serve_forever,daemon=True).start()
threading.Event().wait()
PY
echo "$!" > "$dir/echo.pid"
