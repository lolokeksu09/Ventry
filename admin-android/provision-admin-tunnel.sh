#!/usr/bin/env bash
# Owner-run once on Ubuntu VDS. Input: only a dedicated RSA public key, not owner credentials.
set -euo pipefail
umask 077
[[ "$(id -u)" = 0 && $# = 1 ]] || { echo "Usage: sudo bash provision-admin-tunnel.sh /absolute/public-key.pub" >&2; exit 2; }
user=ventry-tunnel
config=/etc/ssh/sshd_config.d/91-ventry-tunnel.conf
pub="$1"
[[ "$pub" = /* && -f "$pub" ]]
read -r kind blob _ < "$pub"
[[ "$kind" = ssh-rsa && "$blob" =~ ^[A-Za-z0-9+/]+={0,2}$ ]]
ssh-keygen -lf "$pub" >/dev/null
! id "$user" >/dev/null 2>&1 || { echo "Account already exists; refusing to replace keys" >&2; exit 1; }
test ! -e "$config"
test -f /etc/ssh/ssh_host_ecdsa_key.pub
grep -Eq '^ecdsa-sha2-nistp256 ' /etc/ssh/ssh_host_ecdsa_key.pub
/usr/sbin/sshd -t
useradd --create-home --shell /usr/sbin/nologin "$user"
home="$(getent passwd "$user" | cut -d: -f6)"
install -d -m 700 -o "$user" -g "$user" "$home/.ssh"
printf 'restrict,port-forwarding,permitopen="127.0.0.1:18443",permitopen="127.0.0.1:18444" %s %s\n' "$kind" "$blob" > "$home/.ssh/authorized_keys"
chown "$user:$user" "$home/.ssh/authorized_keys"
chmod 600 "$home/.ssh/authorized_keys"
# Keep existing owner access/configuration. The Match block applies only to the new account.
cat > "$config" <<'CONF'
Match User ventry-tunnel
    AuthenticationMethods publickey
    PubkeyAuthentication yes
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    PermitTTY no
    X11Forwarding no
    AllowAgentForwarding no
    AllowStreamLocalForwarding no
    AllowTcpForwarding local
    PermitOpen 127.0.0.1:18443 127.0.0.1:18444
    PermitTunnel no
    MaxSessions 0
Match all
CONF
check() {
    /usr/sbin/sshd -t || return 1
    local effective
    effective="$(/usr/sbin/sshd -T -C user=ventry-tunnel,host=localhost,addr=127.0.0.1)" || return 1
    for rule in 'authenticationmethods publickey' 'passwordauthentication no' 'kbdinteractiveauthentication no' 'allowtcpforwarding local' 'allowstreamlocalforwarding no' 'allowagentforwarding no' 'maxsessions 0' 'permittty no' 'permitopen 127.0.0.1:18443 127.0.0.1:18444'; do
        grep -Fxq "$rule" <<< "$effective" || return 1
    done
}
if ! check; then
    rm -f "$config"
    echo "SSH policy rejected; new account retained but authorized key disabled" >&2
    mv "$home/.ssh/authorized_keys" "$home/.ssh/authorized_keys.disabled"
    exit 1
fi
if ! systemctl reload ssh; then
    rm -f "$config"
    mv "$home/.ssh/authorized_keys" "$home/.ssh/authorized_keys.disabled"
    /usr/sbin/sshd -t && systemctl reload ssh || true
    exit 1
fi
echo VENTRY_TUNNEL_ACCOUNT_READY
